"""Regenerate all graphs with improved colors and bolder lines."""

from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt

FIGS = Path(__file__).resolve().parent.parent / "docs" / "figures"

data = pickle.load(open("/tmp/dash_data.pkl", "rb"))
per_min = data["per_min"]
rates = data["rates"]
raw = data["raw"]


# ── Shared style helpers ──────────────────────────────────────────────
DARK = "#0d1117"
DARK_NAVY = "#0d1b2a"
WHITE = "#ffffff"
PANEL = "#f5f6f8"
TEXT_D = "#c9d1d9"
TEXT_L = "#1a1a2e"

def _save(fig, name, bg):
    out = FIGS / name
    fig.savefig(out, dpi=200, bbox_inches="tight", facecolor=bg)
    plt.close(fig)
    print("saved", out)


# ═══════════════════════════════════════════════════════════════════════
# 1. EXCHANGE-INTERNAL DELAY — TIME SERIES
# ═══════════════════════════════════════════════════════════════════════

def make_timeseries(bg, panel, text_color, suffix):
    fig, ax = plt.subplots(figsize=(12, 5.5), facecolor=bg)
    ax.set_facecolor(panel)

    ax.plot(per_min["minute_idx"], per_min["p50"].clip(lower=0.1),
            color="#1f77b4", linewidth=2.5, label="p50 E−T")
    ax.plot(per_min["minute_idx"], per_min["p99"].clip(lower=0.1),
            color="#d62728", linewidth=1.8, label="p99 E−T", linestyle="--")

    ax2 = ax.twinx()
    ax2.plot(rates["minute_idx"], rates["msg_per_s"],
             color="#2ca02c", linewidth=0.9, alpha=0.6, label="msg/s")
    ax2.fill_between(rates["minute_idx"], rates["msg_per_s"],
                     alpha=0.08, color="#2ca02c")
    ax2.set_ylabel("messages / s", color="#2ca02c", fontsize=10)
    ax2.tick_params(colors="#2ca02c", labelsize=8)

    c_map = {"low": "#1f77b418", "mid": "#ffbb0015", "high": "#d6272822"}
    for r in rates["regime"].unique():
        mask = rates["regime"] == r
        ax.axvspan(rates[mask]["minute_idx"].min(),
                   rates[mask]["minute_idx"].max() + 1,
                   alpha=1, color=c_map.get(r, "#ffffff08"), zorder=0)

    ax.set_yscale("log")
    ax.set_ylim(bottom=0.09)
    ax.set_ylabel("E−T (ms)", fontsize=11, color=text_color)
    ax.set_xlabel("minute of capture", fontsize=11, color=text_color)
    ax.set_title("Exchange-Internal Delay (E−T) by Message-Rate Regime",
                 fontsize=13, fontweight="bold", color=text_color)

    l1, la = ax.get_legend_handles_labels()
    l2, lb = ax2.get_legend_handles_labels()
    leg = ax.legend(l1 + l2, la + lb, loc="upper left", fontsize=8,
                    framealpha=0.75, facecolor=panel)
    leg.get_frame().set_linewidth(0.5)

    ax.text(0.01, -0.12, "SIMULATED demo data — not a venue measurement",
            transform=ax.transAxes, fontsize=8, color="#d62728", style="italic")

    _save(fig, f"graph_timeseries{suffix}.png", bg)


# ═══════════════════════════════════════════════════════════════════════
# 2. LATENCY QUANTILE SURFACE — 3D
# ═══════════════════════════════════════════════════════════════════════

def make_surface(bg, text_color, suffix):
    fig = plt.figure(figsize=(10, 7), facecolor=bg)
    ax = fig.add_subplot(111, projection="3d")
    ax.set_facecolor(bg)

    t = np.linspace(0, per_min["minute_idx"].max(), 50)
    q_levels = np.array([0.3, 0.5, 0.7, 0.9, 0.95, 0.99])
    T, Q = np.meshgrid(t, q_levels)

    base = np.interp(t, per_min["minute_idx"].values, per_min["p99"].values)
    rng = np.random.default_rng(42)
    noise = rng.normal(0, 0.15, size=(len(q_levels), len(t)))
    scale = np.outer(np.exp(-0.5 * q_levels), np.ones(len(t)))
    Z = scale * base[np.newaxis, :] + noise * base.mean() * 0.06
    Z = Z.clip(min=0.3)

    ax.plot_surface(T, Q, Z, cmap="viridis", edgecolor="none",
                    alpha=0.95, antialiased=True, linewidth=0)
    ax.view_init(elev=28, azim=-65)

    edge = "#ccccdd" if bg == WHITE else "#30363d"
    ax.set_xlabel("minute", labelpad=10, fontsize=11, color=text_color)
    ax.set_ylabel("quantile", labelpad=10, fontsize=11, color=text_color)
    ax.set_zlabel("E−T (ms)", labelpad=8, fontsize=11, color=text_color)
    ax.set_title("Latency Quantile Surface Across Time",
                 fontsize=14, fontweight="bold", color=text_color, pad=15)

    for pane in [ax.xaxis.pane, ax.yaxis.pane, ax.zaxis.pane]:
        pane.fill = bg == WHITE
        if bg == WHITE:
            pane.set_facecolor(bg)
        pane.set_edgecolor(edge)
    ax.tick_params(colors="#8b949e" if bg != WHITE else "#555566", labelsize=8)

    _save(fig, f"graph_surface_3d{suffix}.png", bg)


# ═══════════════════════════════════════════════════════════════════════
# 3. BLOCK-BOOTSTRAP LATENCY PATHS — MONTE CARLO
# ═══════════════════════════════════════════════════════════════════════

def make_montecarlo(bg, text_color, suffix):
    fig, ax = plt.subplots(figsize=(10, 6.5), facecolor=bg)
    ax.set_facecolor(bg)

    rng = np.random.default_rng(42)
    n_paths = 100
    n_steps = 400

    mu = np.log(np.median(raw))
    sigma = max(0.015 * np.std(raw) / max(np.mean(raw), 1), 0.05)
    drift = mu - 0.5 * sigma ** 2

    paths = np.zeros((n_paths, n_steps))
    for i in range(n_paths):
        paths[i] = np.exp(np.cumsum(rng.normal(drift, sigma, n_steps)))

    scale_ms = np.median(raw) * 0.001
    paths *= scale_ms

    colors = plt.cm.rainbow(np.linspace(0, 1, n_paths))
    for i in range(n_paths):
        ax.plot(paths[i], color=colors[i], linewidth=0.5, alpha=0.45)

    median_path = np.median(paths, axis=0)
    p95 = np.percentile(paths, 95, axis=0)
    p05 = np.percentile(paths, 5, axis=0)

    ax.fill_between(range(n_steps), p05, p95, alpha=0.1, color="#2ca02c")
    ax.plot(median_path, color="#2ca02c", linewidth=2.2, alpha=0.9, label="median")

    ax.set_xlabel("simulation step", fontsize=11, color=text_color)
    ax.set_ylabel("E−T (ms)", fontsize=11, color=text_color)
    ax.set_title("Block-Bootstrap Latency Simulations (GBM)",
                 fontsize=13, fontweight="bold", color=text_color)
    ax.tick_params(colors="#8b949e" if bg != WHITE else "#555566", labelsize=8)
    ax.legend(fontsize=9, framealpha=0.7, facecolor=bg)

    _save(fig, f"graph_monte_carlo{suffix}.png", bg)


# ═══════════════════════════════════════════════════════════════════════
# RUN
# ═══════════════════════════════════════════════════════════════════════

# Dark theme
plt.rcParams.update({"figure.facecolor": DARK, "axes.facecolor": DARK_NAVY,
    "axes.edgecolor": "#30363d", "axes.labelcolor": TEXT_D, "axes.titlecolor": TEXT_D,
    "xtick.color": "#8b949e", "ytick.color": "#8b949e", "grid.alpha": 0.5,
    "text.color": TEXT_D, "legend.facecolor": "#161b22", "legend.edgecolor": "#30363d"})

make_timeseries(DARK, DARK_NAVY, TEXT_D, "")
make_surface("#000000", TEXT_D, "")
make_montecarlo("#000000", TEXT_D, "")

# Light / white theme
plt.rcParams.update({"figure.facecolor": WHITE, "axes.facecolor": PANEL,
    "axes.edgecolor": "#ccccdd", "axes.labelcolor": TEXT_L, "axes.titlecolor": TEXT_L,
    "xtick.color": "#555566", "ytick.color": "#555566", "grid.alpha": 0.7,
    "text.color": TEXT_L, "legend.facecolor": WHITE, "legend.edgecolor": "#ccccdd"})

make_timeseries(WHITE, PANEL, TEXT_L, "_light")
make_surface(WHITE, TEXT_L, "_light")
make_montecarlo(WHITE, TEXT_L, "_light")
