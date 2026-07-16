"""Deterministic replay harness.

Replays a raw-frames JSONL log (produced by ``RawFrameRecorder`` or by the
synthetic feed generator) through the *identical* normalization code used
by the live collector. Same input, one knob varied at a time — the
definition of a controlled experiment, and something live exchange
connections can never give you.

Pacing modes
------------
``asap``
    Re-emit as fast as possible. Used for parser benchmarks (EXP-001),
    where the clock under study is the parser, not the network.
``realtime``
    Preserve the recorded inter-arrival gaps (scaled by ``speed``). Used to
    reproduce queueing behavior.
``burst``
    Hold messages and release them in controlled microbursts of ``burst_n``
    every ``burst_period_ms`` — the driver for the socket-buffer-sizing
    experiment (EXP-003) and other tail-stress designs.

The replayed local timestamps are *new* local timestamps taken at replay
time (our clock); the exchange-clock fields (E, T) come from the recording
unchanged. Cross-clock conclusions from replay are therefore meaningless by
construction and are not drawn — replay exists for self-attribution and
parser/receive-path experiments (Modality: self-attribution).
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable, Iterator

from ..clocks import monotonic_ns, now_ns, read_clock_error_budget
from ..schemas import CaptureContext, Event


def iter_raw_frames(path: str | Path) -> Iterator[dict]:
    with open(path, "rb") as fh:
        for line in fh:
            line = line.strip()
            if line:
                yield json.loads(line)


class ReplayCollector:
    def __init__(
        self,
        raw_path: str | Path,
        venue: str,
        normalize: Callable[[bytes, int, int], Event | None],
        region: str = "replay",
    ):
        """``normalize`` must be the live collector's own normalize method."""
        budget = read_clock_error_budget()
        self.ctx = CaptureContext(
            venue=venue,
            region=region,
            clock_error_bound_ns=budget.bound_ns,
            clock_source=budget.source,
        )
        self.raw_path = Path(raw_path)
        self._normalize = normalize
        self._seq = 0

    def normalize(self, payload: bytes, local_recv_ns: int, mono_ns: int) -> Event | None:
        ev = self._normalize(payload, local_recv_ns, mono_ns)
        if ev is not None:
            # Re-stamp with the replay context so replay rows never mix with
            # live captures in group-bys.
            ev.ctx = self.ctx
            self._seq += 1
            ev.seq = self._seq
        return ev

    def events(self, pacing: str = "asap", speed: float = 1.0,
               burst_n: int = 64, burst_period_ms: float = 10.0) -> Iterator[Event]:
        prev_recorded: int | None = None
        prev_emit: float | None = None
        burst_buf: list[dict] = []

        def emit(frame: dict) -> Event | None:
            payload = frame["payload"].encode()
            return self.normalize(payload, now_ns(), monotonic_ns())

        for frame in iter_raw_frames(self.raw_path):
            if pacing == "realtime":
                rec = frame["recv_monotonic_ns"]
                if prev_recorded is not None:
                    gap = (rec - prev_recorded) / 1e9 / speed
                    if gap > 0:
                        time.sleep(min(gap, 1.0))  # cap pathological gaps
                prev_recorded = rec
                ev = emit(frame)
            elif pacing == "burst":
                burst_buf.append(frame)
                if len(burst_buf) < burst_n:
                    continue
                for f in burst_buf:
                    ev = emit(f)
                    if ev is not None:
                        yield ev
                burst_buf = []
                time.sleep(burst_period_ms / 1e3)
                continue
            else:  # asap
                ev = emit(frame)
            if ev is not None:
                yield ev
        for f in burst_buf:
            ev = emit(f)
            if ev is not None:
                yield ev
