"""Append-only Parquet store accessed through DuckDB.

Design notes
------------
* Parquet is written through DuckDB's built-in Parquet support, so the
  store works with or without pyarrow installed.
* One directory per dataset (``events/``, ``derived/...``), one file per
  flushed batch. DuckDB reads the whole directory as a glob, which keeps
  appends cheap and lets a crashed collector leave a consistent store.
* The derived table ``latency_modalities`` precomputes the three honesty
  modalities so dashboards and memos can never accidentally subtract across
  clock domains without the error bound coming along.
"""

from __future__ import annotations

from pathlib import Path

import duckdb
import pandas as pd

EVENTS_DIR = "events"

_MODALITIES_SQL = """
CREATE OR REPLACE TABLE latency_modalities AS
SELECT
    capture_id,
    venue,
    stream,
    symbol,
    region,
    seq,
    event_time_ms,
    -- Modality 1: exchange-internal delay. Same clock at both ends of the
    -- subtraction; immune to our clock error by construction.
    CASE WHEN transaction_time_ms IS NOT NULL
         THEN event_time_ms - transaction_time_ms END AS e_minus_t_ms,
    -- Modality 2: cross-clock apparent latency. Contains transit + bounded
    -- clock offset. The offset bound travels with the row.
    (local_recv_ns / 1000000.0) - event_time_ms AS apparent_latency_ms,
    clock_error_bound_ns / 1000000.0            AS clock_error_bound_ms,
    clock_source,
    payload_bytes,
    local_recv_ns,
    recv_monotonic_ns
FROM events
"""


class Store:
    """A dataset root with an events/ directory and a DuckDB catalog file."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        (self.root / EVENTS_DIR).mkdir(parents=True, exist_ok=True)
        self.con = duckdb.connect(str(self.root / "catalog.duckdb"))
        self._batch_no = self._existing_batches()

    # -- ingestion ------------------------------------------------------

    def _existing_batches(self) -> int:
        return len(list((self.root / EVENTS_DIR).glob("batch_*.parquet")))

    def append(self, rows: list[dict]) -> int:
        """Flush one batch of event rows to a new Parquet file."""
        if not rows:
            return 0
        df = pd.DataFrame(rows)
        path = self.root / EVENTS_DIR / f"batch_{self._batch_no:06d}.parquet"
        self.con.register("_batch", df)
        self.con.execute(
            f"COPY _batch TO '{path}' (FORMAT PARQUET, COMPRESSION ZSTD)"
        )
        self.con.unregister("_batch")
        self._batch_no += 1
        return len(df)

    # -- views ------------------------------------------------------------

    def events_glob(self) -> str:
        return str(self.root / EVENTS_DIR / "batch_*.parquet")

    def refresh(self) -> None:
        """(Re)build the events view and derived modalities table."""
        self.con.execute(
            f"CREATE OR REPLACE VIEW events AS "
            f"SELECT * FROM read_parquet('{self.events_glob()}', union_by_name=true)"
        )
        self.con.execute(_MODALITIES_SQL)

    def df(self, sql: str) -> pd.DataFrame:
        return self.con.execute(sql).df()

    def close(self) -> None:
        self.con.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
