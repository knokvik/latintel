"""Block bootstrap for autocorrelated series.

Per-message latency series are strongly autocorrelated (queueing and
regime persistence), so i.i.d. resampling — and any test that assumes
independence, like Mann-Whitney U on raw samples — manufactures false
positives. The moving block bootstrap resamples *contiguous blocks*,
preserving local dependence, and gives honest confidence intervals for
quantile statistics on real feed data.

Block length defaults to ceil(n^(1/3)), the standard rate-optimal choice
for quantile statistics.
"""

from __future__ import annotations

import math
from typing import Callable

import numpy as np


def default_block_len(n: int) -> int:
    return max(1, math.ceil(n ** (1.0 / 3.0)))


def _resample_blocks(x: np.ndarray, block_len: int, rng: np.random.Generator) -> np.ndarray:
    n = x.size
    n_blocks = math.ceil(n / block_len)
    starts = rng.integers(0, n - block_len + 1, size=n_blocks)
    idx = np.concatenate([np.arange(s, s + block_len) for s in starts])[:n]
    return x[idx]


def block_bootstrap_ci(
    x: np.ndarray,
    stat: Callable[[np.ndarray], float],
    n_boot: int = 1_000,
    block_len: int | None = None,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float, float, float]:
    """Percentile block-bootstrap CI. Returns (point, lo, hi)."""
    x = np.asarray(x, dtype=float)
    n = x.size
    if n == 0:
        return (float("nan"),) * 3
    block_len = block_len or default_block_len(n)
    rng = np.random.default_rng(seed)
    boots = np.empty(n_boot)
    for b in range(n_boot):
        boots[b] = stat(_resample_blocks(x, block_len, rng))
    point = stat(x)
    lo, hi = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
    return point, float(lo), float(hi)


def two_sample_quantile_diff_ci(
    x: np.ndarray,
    y: np.ndarray,
    q: float,
    n_boot: int = 1_000,
    alpha: float = 0.05,
    seed: int = 0,
) -> tuple[float, float, float]:
    """Block-bootstrap CI for Q_q(x) - Q_q(y) on autocorrelated samples.

    Each arm is resampled in blocks with its own length-appropriate block
    size; the difference distribution gives the CI on the effect. This —
    plus an effect-size statement — is the platform's replacement for
    Mann-Whitney U on raw latency samples.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    bx, by = default_block_len(x.size), default_block_len(y.size)
    rng = np.random.default_rng(seed)
    stat = lambda a: float(np.quantile(a, q))
    diffs = np.empty(n_boot)
    for b in range(n_boot):
        diffs[b] = stat(_resample_blocks(x, bx, rng)) - stat(_resample_blocks(y, by, rng))
    point = stat(x) - stat(y)
    lo, hi = np.quantile(diffs, [alpha / 2, 1 - alpha / 2])
    return point, float(lo), float(hi)
