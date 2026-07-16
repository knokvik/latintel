"""Regime slicing by message rate.

Latency data is confounded by regime and diurnal pattern, so no
comparison in this platform is ever made across raw time windows: windows
are bucketed, the message rate is measured per bucket, and quantiles are
reported *per regime* with block-bootstrap CIs.

The MVP slices on measured message rate (tercile thresholds computed from
the data itself). HDBSCAN clustering on (rate, depth, trade intensity,
vol) is Track B — registered in docs/roadmap.md, deliberately not faked
here.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..stats.bootstrap import block_bootstrap_ci


def bucket_rates(modalities: pd.DataFrame, bucket_s: int = 60) -> pd.DataFrame:
    """Messages/second per time bucket."""
    b = modalities.copy()
    b["bucket"] = (b["event_time_ms"] // (bucket_s * 1000)).astype(np.int64)
    rates = b.groupby("bucket").size().rename("n").reset_index()
    rates["msg_per_s"] = rates["n"] / bucket_s
    rates["bucket_start_ms"] = rates["bucket"] * bucket_s * 1000
    return rates


def assign_regimes(rates: pd.DataFrame) -> pd.DataFrame:
    """Tercile regimes from the measured rate distribution itself."""
    q1, q2 = rates["msg_per_s"].quantile([1 / 3, 2 / 3])
    def label(r: float) -> str:
        return "low" if r <= q1 else ("mid" if r <= q2 else "high")
    out = rates.copy()
    out["regime"] = out["msg_per_s"].map(label)
    out["q1"] = round(float(q1), 2)
    out["q2"] = round(float(q2), 2)
    return out


def regime_quantiles(modalities: pd.DataFrame, bucketed: pd.DataFrame,
                     quantiles=(0.5, 0.99), n_boot: int = 300) -> pd.DataFrame:
    """E-T quantiles per regime, block-bootstrap CIs (series are dependent)."""
    df = modalities.dropna(subset=["e_minus_t_ms"]).copy()
    df["bucket"] = (df["event_time_ms"] // 60_000).astype(np.int64)
    merged = df.merge(bucketed[["bucket", "regime"]], on="bucket", how="left")
    rows = []
    for regime, g in merged.groupby("regime"):
        x = g["e_minus_t_ms"].to_numpy()
        row = {"regime": regime, "n": x.size}
        for q in quantiles:
            pt, lo, hi = block_bootstrap_ci(
                x, lambda a: float(np.quantile(a, q)), n_boot=n_boot, seed=int(q * 1000)
            )
            row[f"p{int(q*100)}"] = round(pt, 4)
            row[f"p{int(q*100)}_lo"] = round(lo, 4)
            row[f"p{int(q*100)}_hi"] = round(hi, 4)
        rows.append(row)
    order = {"low": 0, "mid": 1, "high": 2}
    return pd.DataFrame(rows).sort_values("regime", key=lambda s: s.map(order)).reset_index(drop=True)
