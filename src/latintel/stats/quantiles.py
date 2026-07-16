"""Quantile estimators and confidence intervals.

Two complementary tools:

* ``harrell_davis`` — a smooth, efficient quantile point estimate,
* ``order_statistic_ci`` — an exact, distribution-free CI from the
  binomial/order-statistic relationship (valid on i.i.d. samples; on
  autocorrelated series use the block bootstrap in ``bootstrap.py``).

The platform reports quantiles, not means: latency decisions are made on
tails, and means of heavy-tailed latency data are dominated by regime
mixture rather than by the phenomenon under study.
"""

from __future__ import annotations

import numpy as np

from .distmath import betai, binom_cdf


def harrell_davis(x: np.ndarray, q: float) -> float:
    """Harrell-Davis quantile estimator.

    Weights every order statistic by a Beta((n+1)q, (n+1)(1-q)) density;
    lower variance than the raw empirical quantile, especially in tails.
    """
    x = np.sort(np.asarray(x, dtype=float))
    n = x.size
    if n == 0:
        return float("nan")
    a, b = (n + 1) * q, (n + 1) * (1.0 - q)
    i = np.arange(1, n + 1)
    w = np.array([betai(a, b, k / n) - betai(a, b, (k - 1) / n) for k in i])
    return float(np.dot(w, x))


def empirical_quantile(x: np.ndarray, q: float) -> float:
    return float(np.quantile(np.asarray(x, dtype=float), q))


def order_statistic_ci(
    x: np.ndarray, q: float, alpha: float = 0.05
) -> tuple[float, float, float]:
    """Exact distribution-free equal-tailed CI for the q-quantile.

    Uses P(X_(k) <= xi_q) = 1 - B(k-1; n, q) with K ~ Binomial(n, q), so
    coverage = B(s-1) - B(r-1) >= 1 - alpha exactly, with r and s chosen
    by binary search on the exact binomial CDF (incomplete beta).

    Returns (point_estimate, lo, hi). Valid for i.i.d. samples — on
    autocorrelated latency series use ``bootstrap.block_bootstrap_ci``.
    """
    xs = np.sort(np.asarray(x, dtype=float))
    n = xs.size
    if n == 0:
        return (float("nan"),) * 3
    if n < 5:
        point = empirical_quantile(xs, q)
        return point, float(xs[0]), float(xs[-1])

    # CDF table is monotone; binary-search it instead of recomputing.
    # B(j) for j in [0, n-1]
    def B(j: int) -> float:
        return binom_cdf(j, n, q)

    # r = smallest rank with B(r-1) >= alpha/2 approached from below:
    # find largest j with B(j) <= alpha/2, then r = j + 1.
    lo_j, hi_j = -1, n - 1
    while lo_j < hi_j:
        mid = (lo_j + hi_j + 1) // 2
        if B(mid) <= alpha / 2:
            lo_j = mid
        else:
            hi_j = mid - 1
    r = min(max(lo_j + 1, 0), n - 1)

    # s-1 = smallest j with B(j) >= 1 - alpha/2, then s = j + 1.
    lo_j, hi_j = 0, n - 1
    while lo_j < hi_j:
        mid = (lo_j + hi_j) // 2
        if B(mid) >= 1 - alpha / 2:
            hi_j = mid
        else:
            lo_j = mid + 1
    s = min(max(lo_j + 1, 0), n - 1)

    point = empirical_quantile(xs, q)
    return point, float(xs[r]), float(xs[s])
