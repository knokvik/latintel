"""EXP-001 — Parser benchmark: stdlib json vs orjson vs msgspec (replay).

Registered hypothesis (see docs/experiment_log/EXP-001-parser-benchmark.md):
on Binance futures combined-stream frames, orjson parses at least 2x
faster than stdlib json at p50; msgspec (schema-aided) is within 20% of
orjson. Minimum effect worth caring about: 500 ns/frame at p50 (below
that, parser choice is irrelevant at millisecond-scale exchange
distances).

Design notes that make this a controlled experiment rather than a
micro-benchmark beauty contest:

* **Identical input** — the same recorded raw frames for every arm
  (replay harness property).
* **Interleaved order** — frame i is parsed by arms in rotating order
  (i % 3) to cancel cache-warmth and CPU-frequency drift confounds.
* **Timer calibration** — the overhead of the timing call itself is
  measured on an empty loop and reported, so sub-microsecond claims stay
  honest.
* **Statistics** — per-arm p50/p99 with exact order-statistic CIs, and
  pairwise differences with block-bootstrap CIs (timings are
  autocorrelated through CPU state; i.i.d. assumptions are not made).
"""

from __future__ import annotations

import gc
import time
from pathlib import Path

import numpy as np

from ..collectors.replay import iter_raw_frames
from ..parse.parsers import PARSERS
from ..stats.bootstrap import two_sample_quantile_diff_ci
from ..stats.quantiles import order_statistic_ci
from .harness import ExperimentResult, PreRegistration, check_stopping_rule

EXP_ID = "EXP-001"


def preregister(planned_n: int, power_note: str) -> PreRegistration:
    return PreRegistration(
        exp_id=EXP_ID,
        title="Parser: stdlib json vs orjson vs msgspec on identical replayed frames",
        hypothesis=(
            "orjson parses Binance futures frames >= 2x faster than stdlib "
            "json at p50; msgspec (schema-aided) is within 20% of orjson."
        ),
        predicted_direction="orjson < stdlib; msgspec ~= orjson (lower is better)",
        min_effect="500 ns/frame at p50",
        planned_n=planned_n,
        power_note=power_note,
        artifact_controls=[
            "identical recorded input for all arms (replay)",
            "rotating arm order per frame cancels cache/frequency drift",
            "timing-call overhead calibrated on an empty loop and reported",
            "GC disabled during measurement, re-enabled after",
        ],
    )


def calibrate_timer_overhead(n: int = 100_000) -> float:
    """Median cost of the measurement itself (two monotonic_ns calls)."""
    from ..clocks import monotonic_ns

    samples = np.empty(n)
    for i in range(n):
        t0 = monotonic_ns()
        samples[i] = monotonic_ns() - t0
    return float(np.median(samples))


def run(raw_path: str | Path, planned_n: int, power_note: str, out_dir: str | Path) -> ExperimentResult:
    pre = preregister(planned_n, power_note)
    out_dir = Path(out_dir)
    pre.save(out_dir / f"{EXP_ID}_preregistration.json")

    frames = [f["payload"].encode() for f in iter_raw_frames(raw_path)][:planned_n]
    observed_n = len(frames)
    check_stopping_rule(planned_n, observed_n)

    arms = list(PARSERS)
    times = {a: np.empty(observed_n) for a in arms}
    timer_overhead_ns = calibrate_timer_overhead()

    gc.disable()
    try:
        for i, payload in enumerate(frames):
            order = [(arms[(i + k) % len(arms)]) for k in range(len(arms))]
            for arm in order:
                fn = PARSERS[arm]
                t0 = time.monotonic_ns()
                fn(payload)
                times[arm][i] = time.monotonic_ns() - t0
    finally:
        gc.enable()

    metrics, effects = {}, {}
    for arm in arms:
        corrected = times[arm] - timer_overhead_ns
        p50 = order_statistic_ci(corrected, 0.50)
        p99 = order_statistic_ci(corrected, 0.99)
        metrics[arm] = {
            "p50_ns": [round(v, 1) for v in p50],
            "p99_ns": [round(v, 1) for v in p99],
            "mean_ns": round(float(corrected.mean()), 1),
        }
    for a, b in (("orjson", "stdlib"), ("msgspec", "orjson")):
        ca, cb = times[a] - timer_overhead_ns, times[b] - timer_overhead_ns
        d50 = two_sample_quantile_diff_ci(ca, cb, 0.50, n_boot=500, seed=1)
        d99 = two_sample_quantile_diff_ci(ca, cb, 0.99, n_boot=500, seed=2)
        effects[f"{a}_minus_{b}"] = {
            "p50_diff_ns": [round(v, 1) for v in d50],
            "p99_diff_ns": [round(v, 1) for v in d99],
        }

    speedup = metrics["stdlib"]["p50_ns"][0] / max(metrics["orjson"]["p50_ns"][0], 1e-9)
    msg_gap = abs(effects["msgspec_minus_orjson"]["p50_diff_ns"][0])
    base = max(metrics["orjson"]["p50_ns"][0], 1e-9)
    confirmed = speedup >= 2.0 and (msg_gap / base) <= 0.20
    verdict = (
        f"{'confirmed' if confirmed else 'refuted'}: orjson p50 speedup vs stdlib "
        f"= {speedup:.2f}x (registered >= 2x); msgspec within "
        f"{100 * msg_gap / base:.1f}% of orjson at p50 (registered <= 20%)."
    )

    result = ExperimentResult(
        exp_id=EXP_ID,
        planned_n=planned_n,
        observed_n=observed_n,
        stopped_early=False,
        metrics=metrics,
        effects=effects,
        verdict=verdict,
        notes=[
            f"timer overhead calibrated at {timer_overhead_ns:.0f} ns; all reported "
            "times are overhead-corrected",
            "dataset: replayed raw frames (identical input across arms)",
            "null results would be reported with their CIs; see harness.py",
        ],
    )
    result.save(out_dir / f"{EXP_ID}_result.json")
    return result
