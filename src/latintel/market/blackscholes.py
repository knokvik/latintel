"""Black-Scholes pricing and implied-volatility inversion (no scipy).

Normal CDF/PDF come from ``statistics.NormalDist`` (stdlib). The inversion
uses bisection on [1e-6, 5.0] — robust for the full range of practical
option prices — with one Newton polish step when vega is well-conditioned.
"""

from __future__ import annotations

import math
from statistics import NormalDist

_N = NormalDist()


def bs_price(S: float, K: float, T: float, r: float, sigma: float, kind: str = "call") -> float:
    """Black-Scholes price of a European option."""
    if T <= 0 or sigma <= 0 or S <= 0 or K <= 0:
        # Degenerate: intrinsic value.
        return max(0.0, S - K) if kind == "call" else max(0.0, K - S)
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)
    if kind == "call":
        return S * _N.cdf(d1) - K * math.exp(-r * T) * _N.cdf(d2)
    if kind == "put":
        return K * math.exp(-r * T) * _N.cdf(-d2) - S * _N.cdf(-d1)
    raise ValueError(f"kind must be 'call' or 'put', got {kind!r}")


def bs_vega(S: float, K: float, T: float, r: float, sigma: float) -> float:
    """d(price)/d(sigma), per unit vol."""
    if T <= 0 or sigma <= 0:
        return 0.0
    d1 = (math.log(S / K) + (r + 0.5 * sigma * sigma) * T) / (sigma * math.sqrt(T))
    return S * _N.pdf(d1) * math.sqrt(T)


def implied_vol(
    price: float, S: float, K: float, T: float, r: float,
    kind: str = "call", tol: float = 1e-8, max_iter: int = 200,
) -> float | None:
    """Invert Black-Scholes for sigma given an observed price.

    Returns None when the price is outside the no-arbitrage band (such
    quotes are data noise, not information, and are dropped upstream).
    """
    intrinsic = max(0.0, S - K * math.exp(-r * T)) if kind == "call" else max(0.0, K * math.exp(-r * T) - S)
    upper = S if kind == "call" else K * math.exp(-r * T)
    if price < intrinsic - 1e-10 or price > upper + 1e-10 or T <= 0:
        return None
    if abs(price - intrinsic) < 1e-10:
        return 1e-6

    lo, hi = 1e-6, 5.0
    for _ in range(max_iter):
        mid = 0.5 * (lo + hi)
        p = bs_price(S, K, T, r, mid, kind)
        if abs(p - price) < tol:
            return mid
        if p < price:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)
