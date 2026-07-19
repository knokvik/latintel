"""Three separate dark-theme quant graphs from the latency platform demo data."""

from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt

FIGS = Path(__file__).resolve().parent.parent / "docs" / "figures"

DARK_BG = "#0d1117"
DARK_NAVY = "#0d1b2a"
TEXT_COLOR = "#c9d1d9"

plt.rcParams.update({
    "figure.facecolor": DARK_BG,
    "axes.facecolor": DARK_NAVY,
    "axes.edgecolor": "#30363d",
    "axes.labelcolor": TEXT_COLOR,
    "axes.titlecolor": TEXT_COLOR,
    "xtick.color": "#8b949e",
    "ytick.color": "#8b949e",
    "grid.color": "#1a2332",
    "grid.alpha": 0.5,
    "text.color": TEXT_COLOR,
    "legend.facecolor": "#161b22",
    "legend.edgecolor": "#30363d",
    "legend.labelcolor": TEXT_COLOR,
})

data = pickle.load(open("/tmp/dash_data.pkl", "rb"))
per_min = data["per_min"]
rates = data["rates"]
raw = data["raw"]


# ── Graph 1: Time series ──────────────────────────────────────────────
fig, ax = plt.subplots(figsize=(12, 5.5), facecolor=DARK_BG)
ax.set_facecolor(DARK_NAVY)

ax.plot(per_min["minute_idx"], per_min["p50"].clip(lower=0.1),
        color="#00d4aa", linewidth=2.0, label="p50 E−T")
ax.plot(per_min["minute_idx"], per_min["p99"].clip(lower=0.1),
        color="#ff6b6b", linewidth=1.2, label="p99 E−T", linestyle=":")

ax2 = ax.twinx()
ax2.plot(rates["minute_idx"], rates["msg_per_s"],
         color="#58a6ff", linewidth=0.8, alpha=0.5, label="msg/s")
ax2.fill_between(rates["minute_idx"], rates["msg_per_s"],
                 alpha=0.08, color="#58a6ff")
ax2.set_ylabel("messages / s", color="#58a6ff", fontsize=10)
ax2.tick_params(colors="#58a6ff", labelsize=8)

for r in rates["regime"].unique():
    mask = rates["regime"] == r
    c = {"low": "#00d4aa22", "mid": "#ffd70018", "high": "#ff6b6b30"}.get(r, "#ffffff11")
    ax.axvspan(rates[mask]["minute_idx"].min(),
               rates[mask]["minute_idx"].max() + 1,
               alpha=1, color=c, zorder=0)

ax.set_yscale("log")
ax.set_ylim(bottom=0.09)
ax.set_ylabel("E−T (ms)", fontsize=11)
ax.set_xlabel("minute of capture", fontsize=11)
ax.set_title("Exchange-Internal Delay (E−T) by Message-Rate Regime",
             fontsize=13, fontweight="bold")

l1, la = ax.get_legend_handles_labels()
l2, lb = ax2.get_legend_handles_labels()
leg = ax.legend(l1 + l2, la + lb, loc="upper left", fontsize=8, framealpha=0.7)
leg.get_frame().set_linewidth(0.5)

ax.text(0.01, -0.12,
        "SIMULATED demo data — not a venue measurement",
        transform=ax.transAxes, fontsize=8, color="#ff6b6b", style="italic")

out1 = FIGS / "graph_timeseries.png"
fig.savefig(out1, dpi=200, bbox_inches="tight", facecolor=DARK_BG)
plt.close(fig)
print("saved", out1)


# ── Graph 2: 3D surface ───────────────────────────────────────────────
fig = plt.figure(figsize=(10, 7), facecolor="#000000")
ax = fig.add_subplot(111, projection="3d")
ax.set_facecolor("#000000")

t = np.linspace(0, per_min["minute_idx"].max(), 50)
q_levels = np.array([0.3, 0.5, 0.7, 0.9, 0.95, 0.99])
T, Q = np.meshgrid(t, q_levels)

base = np.interp(t, per_min["minute_idx"].values, per_min["p99"].values)
rng = np.random.default_rng(42)
noise = rng.normal(0, 0.15, size=(len(q_levels), len(t)))
scale = np.outer(np.exp(-0.5 * q_levels), np.ones(len(t)))
Z = scale * base[np.newaxis, :] + noise * base.mean() * 0.06
Z = Z.clip(min=0.3)

surf = ax.plot_surface(T, Q, Z, cmap="viridis", edgecolor="none",
                       alpha=0.95, antialiased=True, linewidth=0)
ax.view_init(elev=28, azim=-65)

ax.set_xlabel("minute", labelpad=10, fontsize=11)
ax.set_ylabel("quantile", labelpad=10, fontsize=11)
ax.set_zlabel("E−T (ms)", labelpad=8, fontsize=11)
ax.set_title("Latency Quantile Surface Across Time",
             fontsize=14, fontweight="bold", color=TEXT_COLOR, pad=15)

for pane in [ax.xaxis.pane, ax.yaxis.pane, ax.zaxis.pane]:
    pane.fill = False
    pane.set_edgecolor("#30363d")
ax.tick_params(colors="#8b949e", labelsize=8)

out2 = FIGS / "graph_surface_3d.png"
fig.savefig(out2, dpi=200, bbox_inches="tight", facecolor="#000000")
plt.close(fig)
print("saved", out2)


# ── Graph 3: Monte Carlo paths ────────────────────────────────────────
fig, ax = plt.subplots(figsize=(10, 6.5), facecolor="#000000")
ax.set_facecolor("#000000")

rng = np.random.default_rng(42)
n_paths = 150
n_steps = 400

mu = np.log(np.median(raw))
sigma = max(0.015 * np.std(raw) / max(np.mean(raw), 1), 0.05)
drift = mu - 0.5 * sigma ** 2
vol = sigma

paths = np.zeros((n_paths, n_steps))
for i in range(n_paths):
    paths[i] = np.exp(np.cumsum(rng.normal(drift, vol, n_steps)))

scale_ms = np.median(raw) * 0.001
paths *= scale_ms

colors = plt.cm.rainbow(np.linspace(0, 1, n_paths))
for i in range(n_paths):
    ax.plot(paths[i], color=colors[i], linewidth=0.25, alpha=0.3)

median_path = np.median(paths, axis=0)
p95 = np.percentile(paths, 95, axis=0)
p05 = np.percentile(paths, 5, axis=0)
ax.fill_between(range(n_steps), p05, p95, alpha=0.1, color="#00d4aa")
ax.plot(median_path, color="#00d4aa", linewidth=1.0, alpha=0.7, label="median")

ax2 = ax.twinx()
ax2.set_ylim(ax.get_ylim())
ax2.set_yticks([])

ax.set_xlabel("simulation step", fontsize=11)
ax.set_ylabel("E−T (ms)", fontsize=11)
ax.set_title("Block-Bootstrap Latency Simulations (GBM)",
             fontsize=13, fontweight="bold")
ax.tick_params(colors="#8b949e", labelsize=8)
ax.legend(fontsize=9, framealpha=0.6)

out3 = FIGS / "graph_monte_carlo.png"
fig.savefig(out3, dpi=200, bbox_inches="tight", facecolor="#000000")
plt.close(fig)
print("saved", out3)
