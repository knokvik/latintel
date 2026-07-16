"""Exchange-internal (E-T) latency analysis — Modality 1.

E and T are stamped on the *same* exchange clock, so E-T measures
venue-side handling delay with zero dependence on the collector's clock.
This is the modality that survives any clock-synchronization challenge,
and it is reported first in every memo.

Outputs per (symbol, hour): n, p50/p90/p99 with exact order-statistic
CIs, plus the lag-1 autocorrelation and effective sample size, so the
reader can see the dependence level the CIs must respect.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..stats.ess import ar1_rho, effective_n
from ..stats.quantiles import order_statistic_ci


def et_by_symbol_hour(modalities: pd.DataFrame, quantiles=(0.5, 0.9, 0.99)) -> pd.DataFrame:
    """Summarize E-T by symbol and hour-of-day (exchange clock)."""
    df = modalities.dropna(subset=["e_minus_t_ms"]).copy()
    df["hour"] = (df["event_time_ms"] // 3_600_000) % 24

    rows = []
    for (sym, hour), g in df.groupby(["symbol", "hour"]):
        x = g["e_minus_t_ms"].to_numpy()
        row = {"symbol": sym, "hour": int(hour), "n": x.size,
                   "rho_lag1": round(ar1_rho(x), 3),
                   "effective_n": round(effective_n(x.size, ar1_rho(x)))}
        for q in quantiles:
            pt, lo, hi = order_statistic_ci(x, q)
            row[f"p{int(q*100)}"] = round(pt, 4)
            row[f"p{int(q*100)}_lo"] = round(lo, 4)
            row[f"p{int(q*100)}_hi"] = round(hi, 4)
        rows.append(row)
    return pd.DataFrame(rows).sort_values(["symbol", "hour"]).reset_index(drop=True)


def apparent_latency_summary(modalities: pd.DataFrame) -> pd.DataFrame:
    """Modality 2 summary — apparent latency with its clock error budget.

    The error bound is carried into the output table by construction; a
    chart or memo that drops it is a bug, not a choice.
    """
    df = modalities.dropna(subset=["apparent_latency_ms"])
    rows = []
    for (sym, stream), g in df.groupby(["symbol", "stream"]):
        x = g["apparent_latency_ms"].to_numpy()
        pt, lo, hi = order_statistic_ci(x, 0.99)
        rows.append({
            "symbol": sym, "stream": stream, "n": x.size,
            "p99_apparent_ms": round(pt, 3),
            "p99_lo": round(lo, 3), "p99_hi": round(hi, 3),
            "clock_error_bound_ms": round(float(g["clock_error_bound_ms"].max()), 3),
            "clock_source": g["clock_source"].iloc[0],
        })
    return pd.DataFrame(rows)
