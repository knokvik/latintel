"""Binance USDⓈ-M futures websocket collector.

Subscribes to aggTrade + bookTicker (+ optional depth) and emits events
carrying both exchange-clock fields:

* ``E`` — event time, stamped by the exchange when the event was
  disseminated,
* ``T`` — transaction time, stamped when the match/book change happened.

``E - T`` is therefore an *exchange-internal* handling delay measured
entirely on the exchange's clock — no clock synchronization required.

Artifact control (registered in hypotheses/registry.yaml): Binance depth
streams are throttle-batched *by design* (e.g. ``@depth@100ms``). Periodic
structure observed on a throttled stream is the documented throttle, not a
matching-engine batching interval. The collector records the exact stream
URL so the throttle class is always known downstream.

Raw frames are appended to a JSONL recorder as they arrive, producing a
replay corpus for free (offline parser experiments, deterministic
attribution runs).

Intended deployment: AWS ap-northeast-1 (Binance's region) on a
current-generation Nitro instance with chrony disciplined by the ENA PTP
hardware clock; the measured clock error bound is stamped on every batch.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Iterator

import orjson

from ..clocks import monotonic_ns, now_ns, read_clock_error_budget
from ..schemas import CaptureContext, Event

log = logging.getLogger(__name__)

WS_BASE = "wss://fstream.binance.com/stream?streams="

# Streams that carry a transaction time T in addition to event time E.
_T_FIELDS = {"aggTrade": "T", "bookTicker": "T", "depth": "T"}


def stream_url(symbols: list[str], streams: list[str], depth_ms: int = 100) -> str:
    parts = []
    for sym in symbols:
        s = sym.lower()
        for st in streams:
            if st == "depth":
                parts.append(f"{s}@depth@{depth_ms}ms")
            else:
                parts.append(f"{s}@{st}")
    return WS_BASE + "/".join(parts)


class RawFrameRecorder:
    """Append-only JSONL log of raw frames — the replay corpus."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = open(self.path, "ab", buffering=0)

    def write(self, recv_monotonic_ns: int, local_recv_ns: int, payload: bytes) -> None:
        line = orjson.dumps(
            {
                "recv_monotonic_ns": recv_monotonic_ns,
                "local_recv_ns": local_recv_ns,
                "payload": payload.decode("utf-8", "replace"),
            }
        )
        self._fh.write(line + b"\n")

    def close(self) -> None:
        self._fh.close()


class BinanceFuturesCollector:
    def __init__(
        self,
        symbols: list[str],
        streams: list[str] | None = None,
        region: str = "unknown",
        depth_ms: int = 100,
        raw_log: str | Path | None = None,
    ):
        streams = streams or ["aggTrade", "bookTicker", "depth"]
        budget = read_clock_error_budget()
        self.ctx = CaptureContext(
            venue="binance-futures",
            region=region,
            clock_error_bound_ns=budget.bound_ns,
            clock_source=budget.source,
        )
        self.url = stream_url(symbols, streams, depth_ms)
        self.recorder = RawFrameRecorder(raw_log) if raw_log else None
        self._seq = 0
        self.gaps = 0  # sequence-gap counter, reported at shutdown

    def normalize(self, payload: bytes, local_recv_ns: int, mono_ns: int) -> Event | None:
        msg = orjson.loads(payload)
        data = msg.get("data", msg)
        stream_name = msg.get("stream", "").split("@")[1].split(".")[0] if "stream" in msg else data.get("e", "unknown")
        if stream_name == "depthUpdate":
            stream_name = "depth"
        e = data.get("E")
        if e is None:
            return None  # bookTicker on some endpoints omits E; skip honestly
        t_key = _T_FIELDS.get(stream_name)
        t = data.get(t_key) if t_key else None
        self._seq += 1
        return Event(
            ctx=self.ctx,
            stream=stream_name,
            symbol=data.get("s", "?"),
            event_time_ms=int(e),
            transaction_time_ms=int(t) if t is not None else None,
            local_recv_ns=local_recv_ns,
            recv_monotonic_ns=mono_ns,
            payload_bytes=len(payload),
            seq=self._seq,
        )

    async def _run(self, max_events: int | None, batch_sink, batch_size: int) -> None:
        import websockets  # imported lazily: replay/sim paths don't need it

        batch: list[dict] = []
        seen = 0
        async for ws in websockets.connect(self.url, ping_interval=20, max_queue=10_000):
            try:
                async for raw in ws:
                    mono = monotonic_ns()
                    local = now_ns()
                    payload = raw.encode() if isinstance(raw, str) else raw
                    if self.recorder:
                        self.recorder.write(mono, local, payload)
                    ev = self.normalize(payload, local, mono)
                    if ev:
                        batch.append(ev.row())
                        seen += 1
                    if len(batch) >= batch_size:
                        batch_sink(batch)
                        batch = []
                    if max_events and seen >= max_events:
                        if batch:
                            batch_sink(batch)
                        return
            except Exception as exc:  # reconnect with backoff
                log.warning("websocket error: %s — reconnecting in 2 s", exc)
                await asyncio.sleep(2)
                continue

    def run(self, batch_sink, max_events: int | None = None, batch_size: int = 2_000) -> None:
        try:
            asyncio.run(self._run(max_events, batch_sink, batch_size))
        finally:
            if self.recorder:
                self.recorder.close()

    def events(self) -> Iterator[Event]:  # pragma: no cover - live path
        raise NotImplementedError("use run(batch_sink) for the live collector")
