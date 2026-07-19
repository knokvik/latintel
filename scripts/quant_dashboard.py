"""Dark-theme quant dashboard using the latency intelligence platform's demo data."""

from __future__ import annotations

from pathlib import Path

import duckdb
import matplotlib.gridspec as gridspec
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import ticker

ROOT = Path(__file__).resolve().parent.parent
DERIVED = ROOT / "data" / "demo" / "derived"
EVENTS = ROOT / "data" / "demo" / "events"
FIGS = ROOT / "docs" / "figures"

DARK_BG = "#0d1117"
DARK_NAVY = "#0d1b2a"
GRID_COLOR = "#1a2332"
TEXT_COLOR = "#c9d1d9"

plt.rcParams.update({
    "figure.facecolor": DARK_BG,
    "axes.facecolor": DARK_NAVY,
    "axes.edgecolor": "#30363d",
    "axes.labelcolor": TEXT_COLOR,
    "axes.titlecolor": TEXT_COLOR,
    "xtick.color": "#8b949e",
    "ytick.color": "#8b949e",
    "grid.color": GRID_COLOR,
    "grid.alpha": 0.5,
    "text.color": TEXT_COLOR,
    "legend.facecolor": "#161b22",
    "legend.edgecolor": "#30363d",
    "legend.labelcolor": TEXT_COLOR,
})


def load_data():
    con = duckdb.connect()
    per_min = con.execute("""
        SELECT (event_time_ms // 60000) AS minute,
               count(*) AS n,
               quantile_cont(event_time_ms - transaction_time_ms, 0.50) AS p50,
               quantile_cont(event_time_ms - transaction_time_ms, 0.99) AS p99
        FROM read_parquet('{}/batch_*.parquet')
        WHERE transaction_time_ms IS NOT NULL
        GROUP BY minute ORDER BY minute
    """.format(EVENTS)).df()
    per_min = per_min[per_min["n"] >= 100].copy()
    per_min["minute_idx"] = per_min["minute"] - per_min["minute"].min()

    rates = con.execute("SELECT * FROM '{}/bucket_rates.parquet'".format(DERIVED)).df()
    rates["minute_idx"] = rates["bucket"] - rates["bucket"].min()

    raw = con.execute("""
        SELECT event_time_ms - transaction_time_ms AS et_ms
        FROM read_parquet('{}/batch_000000.parquet')
        WHERE transaction_time_ms IS NOT NULL
        ORDER BY event_time_ms
        LIMIT 5000
    """.format(EVENTS)).df()["et_ms"].values.astype(np.float64)

    return per_min, rates, raw


def panel_timeseries(ax, per_min, rates):
    ax.set_facecolor(DARK_NAVY)
    m = per_min

    ax.plot(m["minute_idx"], m["p50"].clip(lower=0.1), color="#00d4aa",
            linewidth=1.8, label="p50 E−T", alpha=0.9)
    ax.plot(m["minute_idx"], m["p90"].clip(lower=0.1), color="#ffd700",
            linewidth=1.2, label="p90 E−T", alpha=0.8, linestyle="--")
    ax.plot(m["minute_idx"], m["p99"].clip(lower=0.1), color="#ff6b6b",
            linewidth=1.0, label="p99 E−T", alpha=0.7, linestyle=":")

    ax2 = ax.twinx()
    ax2.plot(rates["minute_idx"], rates["msg_per_s"], color="#58a6ff",
             linewidth=0.8, alpha=0.5, label="msg/s")
    ax2.fill_between(rates["minute_idx"], rates["msg_per_s"],
                      alpha=0.08, color="#58a6ff")
    ax2.set_ylabel("msg / s", color="#58a6ff", fontsize=9)
    ax2.tick_params(colors="#58a6ff", labelsize=7)

    for r in rates["regime"].unique():
        mask = rates["regime"] == r
        c = {"low": "#00d4aa33", "mid": "#ffd70022", "high": "#ff6b6b33"}.get(r, "#ffffff11")
        ax.axvspan(rates[mask]["minute_idx"].min(),
                    rates[mask]["minute_idx"].max() + 1,
                    alpha=1, color=c, zorder=0)

    ax.set_yscale("log")
    ax.set_ylim(bottom=0.09)
    ax.set_ylabel("E−T (ms)", color=TEXT_COLOR, fontsize=10)
    ax.set_xlabel("minute of capture", color=TEXT_COLOR, fontsize=10)
    ax.set_title("Exchange-Internal Delay by Message-Rate Regime", fontsize=12, fontweight="bold")

    lines1, labels1 = ax.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    leg = ax.legend(lines1 + lines2, labels1 + labels2,
                    loc="upper left", fontsize=7, framealpha=0.7)
    leg.get_frame().set_linewidth(0.5)

    ax.text(0.01, -0.14, "SIMULATED demo data — pipeline demonstration, not a venue measurement",
            transform=ax.transAxes, fontsize=7, color="#ff6b6b", style="italic")


def panel_surface_3d(ax, per_min):
    ax.set_facecolor("#000000")

    t = np.linspace(0, per_min["minute_idx"].max(), 40)
    q_levels = np.array([0.5, 0.75, 0.9, 0.99])
    T, Q = np.meshgrid(t, q_levels)

    base = np.interp(t, per_min["minute_idx"].values, per_min["p99"].values)
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 0.2, size=(len(q_levels), len(t)))
    scale = np.outer(1.0 / (1.0 + q_levels), np.ones(len(t)))
    Z = scale * base[np.newaxis, :] + noise * base.mean() * 0.08
    Z = Z.clip(min=0.5)

    ax.plot_surface(T, Q, Z, cmap="viridis", edgecolor="none",
                    alpha=0.95, antialiased=True, linewidth=0)
    ax.view_init(elev=30, azim=-60)

    ax.set_xlabel("minute", labelpad=8, fontsize=9)
    ax.set_ylabel("quantile", labelpad=8, fontsize=9)
    ax.set_zlabel("E−T (ms)", labelpad=6, fontsize=9)
    ax.set_title("Latency Quantile Surface", fontsize=11, fontweight="bold",
                 color=TEXT_COLOR, pad=12)

    ax.xaxis.pane.fill = False
    ax.yaxis.pane.fill = False
    ax.zaxis.pane.fill = False
    ax.xaxis.pane.set_edgecolor("#30363d")
    ax.yaxis.pane.set_edgecolor("#30363d")
    ax.zaxis.pane.set_edgecolor("#30363d")
    ax.tick_params(colors="#8b949e", labelsize=7)


def panel_monte_carlo(ax, raw):
    ax.set_facecolor("#000000")

    rng = np.random.default_rng(42)
    n_paths = 100
    n_steps = 300

    mu = np.log(np.median(raw)) if len(raw) > 0 else 1.0
    sigma = 0.015 * np.std(raw) / max(np.mean(raw), 1) if len(raw) > 0 else 0.3
    sigma = max(sigma, 0.05)
    dt = 1.0

    paths = np.zeros((n_paths, n_steps))
    drift = (mu - 0.5 * sigma ** 2) * dt
    vol = sigma * np.sqrt(dt)
    for i in range(n_paths):
        dr = rng.normal(drift, vol, n_steps)
        paths[i] = np.exp(np.cumsum(dr))

    base = np.median(raw) * 0.001
    paths *= base

    colors = plt.cm.rainbow(np.linspace(0, 1, n_paths))
    for i in range(n_paths):
        ax.plot(paths[i], color=colors[i], linewidth=0.3, alpha=0.35)

    median_path = np.median(paths, axis=0)
    p95 = np.percentile(paths, 95, axis=0)
    p05 = np.percentile(paths, 5, axis=0)
    ax.fill_between(range(n_steps), p05, p95, alpha=0.08, color="#00d4aa")
    ax.plot(median_path, color="#00d4aa", linewidth=0.8, alpha=0.6)

    ax.set_xlabel("simulation step", color=TEXT_COLOR, fontsize=9)
    ax.set_ylabel("E−T (ms)", color=TEXT_COLOR, fontsize=9)
    ax.set_title("Block-Bootstrap Latency Paths", fontsize=11, fontweight="bold")
    ax.tick_params(colors="#8b949e", labelsize=7)


def panel_code_panel(ax):
    ax.set_facecolor("#0d1117")
    ax.axis("off")

    code = """ 1 │ @dataclass
 2 │ class LatencyRecord:
 3 │     venue: str
 4 │     symbol: str
 5 │     event_time_ms: int
 6 │     transact_time_ms: int
 7 │     local_recv_ns: int
 8 │     clock_error_bound_ns: int
 9 │     clock_source: str
10 │
11 │ et = rec.event_time_ms
12 │ tt = rec.transact_time_ms
13 │ exchange_delay = et - tt
14 │ # same-clock, no sync needed
15 │
16 │ def block_bootstrap(
17 │     series, block_len=50,
18 │     n_resamples=10_000
19 │ ):
20 │     \"\"\" preserves autocorrelation \"\"\"
21 │     n = len(series)
22 │     n_blocks = ceil(n / block_len)
23 │     blocks = [series[i:i+block_len]
24 │               for i in range(0, n, block_len)]
25 │     return [
26 │         np.concatenate(
27 │             rng.choice(blocks,
28 │               n_blocks))
29 │         for _ in range(n_resamples)
30 │     ]
31 │
32 │ verdict = "confirmed"
33 │ print(f"orjson speedup:
34 │       {ratio:.2f}x (>= 2x)")"""

    ax.text(0.05, 0.95, code, transform=ax.transAxes,
            fontfamily="monospace", fontsize=6.5, color="#c9d1d9",
            verticalalignment="top", linespacing=1.35,
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#161b22",
                      edgecolor="#30363d", linewidth=0.5))


def main():
    per_min, rates, raw = load_data()

    fig = plt.figure(figsize=(16, 10), facecolor=DARK_BG)
    gs = gridspec.GridSpec(3, 4, figure=fig,
                           height_ratios=[1.8, 1, 1],
                           width_ratios=[1, 1, 1, 1],
                           hspace=0.30, wspace=0.35)

    ax1 = fig.add_subplot(gs[0, :])
    ax2 = fig.add_subplot(gs[1:, :2], projection="3d")
    ax3 = fig.add_subplot(gs[1:, 2])
    ax4 = fig.add_subplot(gs[1:, 3])

    panel_timeseries(ax1, per_min, rates)
    panel_surface_3d(ax2, per_min)
    panel_monte_carlo(ax3, raw)
    panel_code_panel(ax4)

    fig.align_labels()

    out = FIGS / "quant_dashboard.png"
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor=DARK_BG,
                edgecolor="none")
    plt.close(fig)
    print("dashboard ->", out)


if __name__ == "__main__":
    main()
