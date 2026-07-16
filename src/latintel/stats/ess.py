"""Effective sample size under autocorrelation.

Treating N autocorrelated latency samples as N independent ones inflates
test statistics by roughly sqrt((1+rho)/(1-rho)) under an AR(1) model:

    rho = 0.3 -> 1.36x   rho = 0.5 -> 1.73x
    rho = 0.7 -> 2.38x   rho = 0.9 -> 4.36x

i.e. at the autocorrelation levels typical of message latency, a naive
z-test "discovers" significant effects that are pure dependence artifact.
These helpers quantify the inflation on the actual series so that every
reported result can state the assumption it survives.
"""

from __future__ import annotations

import numpy as np


def ar1_rho(x: np.ndarray) -> float:
    """Lag-1 autocorrelation of a series."""
    x = np.asarray(x, dtype=float)
    if x.size < 3:
        return 0.0
    a, b = x[:-1] - x.mean(), x[1:] - x.mean()
    denom = float(np.sqrt((a**2).sum() * (b**2).sum()))
    return float((a * b).sum() / denom) if denom > 0 else 0.0


def effective_n(n: int, rho: float) -> float:
    """AR(1) effective sample size: n * (1 - rho) / (1 + rho)."""
    rho = min(max(rho, -0.999), 0.999)
    return n * (1.0 - rho) / (1.0 + rho)


def z_inflation(rho: float) -> float:
    """Factor by which a naive z-score is inflated: sqrt((1+rho)/(1-rho))."""
    rho = min(max(rho, -0.999), 0.999)
    return float(np.sqrt((1.0 + rho) / (1.0 - rho)))
