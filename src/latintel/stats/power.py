"""Power analysis: derive trial lengths from measured rates, never assert them.

The asymptotic variance of the empirical q-quantile on n i.i.d. draws is

    Var(xi_q_hat) ≈ q(1 - q) / (n * f(xi_q)^2)

so the 95% CI half-width is z * sqrt(q(1-q)/n) / f(xi_q). Tail quantiles
are *expensive*: for a realistic lognormal latency model (median 1 ms,
sigma 0.6), the p99 half-width is about ±4% at n = 10k and ±1.4% at
n = 100k, while p99.9 costs ±10.6% / ±3.4% — a 5% p99.9 effect is inside
the estimation noise at typical 30-minute message counts. Trial lengths
in this platform are therefore *computed* from the measured message rate
and the target quantile, and stated in the pre-registration note.

``required_n`` uses the asymptotic formula; ``mc_ci_halfwidth`` provides a
Monte-Carlo cross-check.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .distmath import norm_pdf, norm_ppf


@dataclass(frozen=True)
class LognormalModel:
    """Latency model fitted or assumed: log X ~ N(mu, sigma^2)."""

    mu: float
    sigma: float

    @classmethod
    def from_median_sigma(cls, median: float, sigma: float) -> "LognormalModel":
        return cls(mu=math.log(median), sigma=sigma)

    @classmethod
    def fit(cls, x: np.ndarray) -> "LognormalModel":
        lx = np.log(np.asarray(x, dtype=float))
        return cls(mu=float(lx.mean()), sigma=float(lx.std(ddof=1)))

    def quantile(self, q: float) -> float:
        return math.exp(self.mu + self.sigma * norm_ppf(q))

    def pdf(self, x: float) -> float:
        z = (math.log(x) - self.mu) / self.sigma
        return norm_pdf(z) / (x * self.sigma)


def asymptotic_ci_halfwidth(model: LognormalModel, q: float, n: int, alpha: float = 0.05) -> float:
    """Absolute CI half-width on the q-quantile (same units as the model)."""
    xi = model.quantile(q)
    f = model.pdf(xi)
    z = norm_ppf(1 - alpha / 2)
    return z * math.sqrt(q * (1 - q) / n) / f


def required_n(
    model: LognormalModel,
    q: float,
    rel_halfwidth: float,
    alpha: float = 0.05,
) -> int:
    """n needed for the q-quantile CI half-width to be `rel_halfwidth` * xi_q.

    Example: to *resolve* a 5% effect on p99 you need the half-width at or
    below ~2.5% of the quantile, i.e. rel_halfwidth=0.025.
    """
    xi = model.quantile(q)
    f = model.pdf(xi)
    z = norm_ppf(1 - alpha / 2)
    h = rel_halfwidth * xi
    return math.ceil((z ** 2) * q * (1 - q) / (f * h) ** 2)


def trial_duration_s(required: int, measured_msg_per_s: float) -> float:
    """Seconds of collection needed at the *measured* message rate."""
    if measured_msg_per_s <= 0:
        raise ValueError("message rate must be positive — measure it first")
    return required / measured_msg_per_s


def mc_ci_halfwidth(
    model: LognormalModel, q: float, n: int, n_mc: int = 400, alpha: float = 0.05, seed: int = 0
) -> float:
    """Monte-Carlo cross-check of the asymptotic half-width."""
    rng = np.random.default_rng(seed)
    ests = np.empty(n_mc)
    for i in range(n_mc):
        sample = rng.lognormal(model.mu, model.sigma, size=n)
        ests[i] = np.quantile(sample, q)
    lo, hi = np.quantile(ests, [alpha / 2, 1 - alpha / 2])
    return float((hi - lo) / 2)
