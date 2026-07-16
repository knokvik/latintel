"""Record schema: both clock domains plus the clock error bound, per record.

The store is append-only Parquet (via DuckDB), one row per received stream
event. Every row carries:

* exchange-clock fields (``event_time_ms`` = E, ``transaction_time_ms`` = T
  where the venue publishes one),
* local-clock fields (``local_recv_ns``),
* the local clock error bound at collection time
  (``clock_error_bound_ns`` + ``clock_source``), so no downstream table can
  ever outrun the measurement that produced it, and
* provenance (venue, stream, symbol, collector region, capture id).
"""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field

# Columns in storage order. DuckDB infers types from the first written batch;
# they are pinned in store.py's DDL for the derived tables.
COLUMNS = [
    "capture_id",           # uuid per collection run
    "venue",                # "binance-futures", "coinbase", "kraken", "replay:iex", ...
    "stream",               # "aggTrade" | "bookTicker" | "depth" | ...
    "symbol",               # "BTCUSDT"
    "region",               # collector vantage point, e.g. "ap-northeast-1"
    "event_time_ms",        # E: exchange event time (exchange clock)
    "transaction_time_ms",  # T: exchange transaction time, None if not published
    "local_recv_ns",        # local receive timestamp (our clock)
    "payload_bytes",        # raw frame size
    "clock_error_bound_ns", # error bound of our clock when this row was written
    "clock_source",         # how the bound was obtained
    "seq",                  # monotonically increasing per (capture_id, stream)
    "recv_monotonic_ns",    # CLOCK_MONOTONIC twin, for same-machine deltas
]


@dataclass
class CaptureContext:
    """Identifies one collection run; stamped onto every record it emits."""

    venue: str
    region: str
    clock_error_bound_ns: int
    clock_source: str
    capture_id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    started_ns: int = field(default_factory=time.time_ns)


@dataclass
class Event:
    """One received stream event, normalized across venues."""

    ctx: CaptureContext
    stream: str
    symbol: str
    event_time_ms: int
    transaction_time_ms: int | None
    local_recv_ns: int
    recv_monotonic_ns: int
    payload_bytes: int
    seq: int

    def row(self) -> dict:
        return {
            "capture_id": self.ctx.capture_id,
            "venue": self.ctx.venue,
            "stream": self.stream,
            "symbol": self.symbol,
            "region": self.ctx.region,
            "event_time_ms": self.event_time_ms,
            "transaction_time_ms": self.transaction_time_ms,
            "local_recv_ns": self.local_recv_ns,
            "payload_bytes": self.payload_bytes,
            "clock_error_bound_ns": self.ctx.clock_error_bound_ns,
            "clock_source": self.ctx.clock_source,
            "seq": self.seq,
            "recv_monotonic_ns": self.recv_monotonic_ns,
        }
