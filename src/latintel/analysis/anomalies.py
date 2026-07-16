"""Anomaly annotation and artifact controls.

Two jobs:

1. Flag time buckets whose E-T p99 escapes the baseline's block-bootstrap
   confidence band — candidate findings, annotated for the memo. These are
   *candidates*: each must survive its registered artifact control before
   it is believed.

2. The throttle-artifact detector: if a depth stream's event times align
   to a documented throttle boundary (e.g. E % 100 == 0 on a @depth@100ms
   stream), the periodicity is the *documented stream throttle*, not a
   matching-engine batching interval. Confusing the two is the canonical
   error this platform exists to prevent, so the check runs automatically
   and its result is attached to every depth-stream finding.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..stats.bootstrap import block_bootstrap_ci


def detect_throttle_alignment(events: pd.DataFrame, boundary_ms: int = 100) -> dict:
    """Fraction of event timestamps aligned to a throttle boundary."""
    aligned = (events["event_time_ms"] % boundary_ms == 0).mean()
    return {
        "boundary_ms": boundary_ms,
        "aligned_fraction": round(float(aligned), 4),
        "is_throttled": bool(aligned > 0.8),
        "interpretation": (
            f"{100*aligned:.0f}% of event times are multiples of {boundary_ms} ms — "
            "consistent with the documented stream throttle; periodicity here is a "
            "feed artifact and must not be attributed to the matching engine."
            if aligned > 0.8 else
            "no throttle-alignment artifact detected at this boundary."
        ),
    }


def flag_anomalous_buckets(modalities: pd.DataFrame, n_boot: int = 200,
                           seed: int = 0) -> pd.DataFrame:
    """Buckets whose p99 E-T exceeds the global baseline's bootstrap CI."""
    df = modalities.dropna(subset=["e_minus_t_ms"]).copy()
    df["bucket"] = (df["event_time_ms"] // 60_000).astype(np.int64)

    x_all = df["e_minus_t_ms"].to_numpy()
    _, _, base_hi = block_bootstrap_ci(
        x_all, lambda a: float(np.quantile(a, 0.99)), n_boot=n_boot, seed=seed
    )

    per_bucket = (
        df.groupby("bucket")["e_minus_t_ms"]
        .agg(n="size", p99=lambda a: float(np.quantile(a, 0.99)),
             p50=lambda a: float(np.quantile(a, 0.50)))
        .reset_index()
    )
    per_bucket["bucket_start_ms"] = per_bucket["bucket"] * 60_000
    per_bucket["baseline_p99_hi"] = round(float(base_hi), 4)
    per_bucket["anomalous"] = per_bucket["p99"] > base_hi
    return per_bucket.sort_values("bucket").reset_index(drop=True)
