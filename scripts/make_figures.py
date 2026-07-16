"""Regenerate the README figures from data/demo/derived.

Every figure is produced from stored tables (never hand-drawn numbers),
and every Modality-2 figure carries the clock error bound in its title.
Figures from the bundled demo dataset are watermarked SIMULATED.

Usage: PYTHONPATH=src python scripts/make_figures.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
sys.path.insert(0, str(Path(sys.executable).parent.parent.parent))

from daimon_runtime import setup_plot  # noqa: E402

import duckdb  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import seaborn as sns  # noqa: E402

sns.set_theme(style="whitegrid", context="talk")
setup_plot()

from latintel.stats.power import LognormalModel, asymptotic_ci_halfwidth  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DERIVED = ROOT / "data" / "demo" / "derived"
FIGS = ROOT / "docs" / "figures"
SIM_NOTE = "SIMULATED demo data — pipeline demonstration, not a venue measurement"


def _read(name: str) -> pd.DataFrame:
    return duckdb.sql(f"SELECT * FROM '{DERIVED}/{name}.parquet'").df()


def fig_et_distributions() -> None:
    con = duckdb.connect()
    per_min = con.execute(
        f"""
        SELECT (event_time_ms // 60000) AS minute,
               count(*) AS n,
               quantile_cont(event_time_ms - transaction_time_ms, 0.50) AS p50,
               quantile_cont(event_time_ms - transaction_time_ms, 0.90) AS p90,
               quantile_cont(event_time_ms - transaction_time_ms, 0.99) AS p99
        FROM read_parquet('{DERIVED.parent}/events/batch_*.parquet')
        WHERE transaction_time_ms IS NOT NULL
        GROUP BY minute ORDER BY minute
        """
    ).df()
    per_min = per_min[per_min["n"] >= 100]  # drop ragged partial minutes
    rates = _read("bucket_rates")
    high_minutes = sorted(rates.loc[rates["regime"] == "high", "bucket"] - rates["bucket"].min())

    m = per_min.copy()
    m["minute"] -= m["minute"].min()
    fig, ax = plt.subplots(figsize=(11, 5.5))
    for col, ls, label in (("p50", "--", "p50"), ("p90", "-.", "p90"), ("p99", "-", "p99")):
        ax.plot(m["minute"], m[col].clip(lower=0.1), ls, label=label, lw=1.6)
    # Shade each contiguous run of recovered high-rate buckets.
    runs: list[tuple[int, int]] = []
    for b in high_minutes:
        if runs and b == runs[-1][1] + 1:
            runs[-1] = (runs[-1][0], b)
        else:
            runs.append((b, b))
    for i, (lo, hi) in enumerate(runs):
        ax.axvspan(lo, hi + 1, color="crimson", alpha=0.08,
                   label="high-rate regime (recovered from data)" if i == 0 else None)
    ax.set_yscale("log")
    ax.set_ylim(bottom=0.09)
    ax.set_xlabel("minute of capture")
    ax.set_ylabel("E−T (ms)")
    ax.set_title("Exchange-internal delay (E−T) per minute — same-clock, no sync assumptions")
    ax.legend(fontsize=10)
    ax.text(0.01, -0.16,
            "JSON timestamps are ms-granular, so E−T is integer-quantized; "
            "sub-ms mass is shown at the 0.1 ms floor. " + SIM_NOTE,
            transform=ax.transAxes, fontsize=9, color="crimson")
    fig.savefig(FIGS / "fig1_et_by_hour.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_regimes() -> None:
    rates = _read("bucket_rates")
    rq = _read("regime_quantiles")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    ax1.plot(rates["bucket"] - rates["bucket"].min(), rates["msg_per_s"], lw=1)
    ax1.set_xlabel("minute")
    ax1.set_ylabel("messages / s")
    ax1.set_title("Message rate per minute (regime driver)")
    order = ["low", "mid", "high"]
    rq = rq.set_index("regime").loc[[r for r in order if r in set(rq['regime'])]]
    x = np.arange(len(rq))
    b1 = ax2.bar(x - 0.2, rq["p50"], width=0.4, label="p50")
    b2 = ax2.bar(x + 0.2, rq["p99"], width=0.4, label="p99",
                 yerr=[rq["p99"] - rq["p99_lo"], rq["p99_hi"] - rq["p99"]], capsize=4)
    ax2.bar_label(b1, fmt="%.2f", fontsize=9)
    ax2.bar_label(b2, fmt="%.1f", fontsize=9)
    ax2.set_xticks(x, rq.index)
    ax2.set_ylabel("E−T (ms)")
    ax2.set_title("E−T per message-rate regime (block-bootstrap CIs)")
    ax2.legend()
    for ax in (ax1, ax2):
        ax.text(0.01, -0.18, SIM_NOTE, transform=ax.transAxes, fontsize=9, color="crimson")
    fig.tight_layout()
    fig.savefig(FIGS / "fig2_regimes.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_power() -> None:
    m = LognormalModel.from_median_sigma(1.0, 0.6)
    ns = np.logspace(3, 7, 60).astype(int)
    fig, ax = plt.subplots(figsize=(9, 5.5))
    for q, label in ((0.99, "p99"), (0.999, "p99.9")):
        xi = m.quantile(q)
        hw = np.array([100 * asymptotic_ci_halfwidth(m, q, int(n)) / xi for n in ns])
        ax.plot(ns, hw, label=f"{label} CI half-width (% of quantile)")
    ax.axhline(5, ls="--", c="crimson", label="registered 5% target effect")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("messages collected (n)")
    ax.set_ylabel("95% CI half-width (% of quantile)")
    ax.set_title("Why trial length is derived, not asserted — lognormal model "
                 "(median 1 ms, σ=0.6)")
    ax.legend()
    ax.text(0.01, -0.16, "Model figure — real derivations use measured message "
            "rates (stats/power.py)", transform=ax.transAxes, fontsize=9,
            color="dimgray")
    fig.savefig(FIGS / "fig3_power.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def fig_experiment() -> None:
    res = json.loads((DERIVED / "EXP-001_result.json").read_text())
    arms = list(res["metrics"])
    p50 = [res["metrics"][a]["p50_ns"][0] for a in arms]
    p50_lo = [res["metrics"][a]["p50_ns"][1] for a in arms]
    p50_hi = [res["metrics"][a]["p50_ns"][2] for a in arms]
    p99 = [res["metrics"][a]["p99_ns"][0] for a in arms]
    x = np.arange(len(arms))
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.bar(x - 0.2, p50, width=0.4, label="p50",
           yerr=[np.array(p50) - p50_lo, np.array(p50_hi) - p50], capsize=4)
    ax.bar(x + 0.2, p99, width=0.4, label="p99")
    ax.set_xticks(x, arms)
    ax.set_ylabel("parse time (ns / frame)")
    ax.set_title(f"EXP-001 report card — {res['verdict'].split(':')[0]}")
    ax.legend()
    ax.text(0.01, -0.16, f"n={res['observed_n']} identical replayed frames · "
            "order-statistic CIs on p50 · " + SIM_NOTE,
            transform=ax.transAxes, fontsize=9, color="crimson")
    fig.savefig(FIGS / "fig4_exp001.png", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    FIGS.mkdir(parents=True, exist_ok=True)
    fig_et_distributions()
    fig_regimes()
    fig_power()
    fig_experiment()
    print("figures ->", FIGS)


if __name__ == "__main__":
    main()
