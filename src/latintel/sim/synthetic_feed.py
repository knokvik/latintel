"""Synthetic Binance-shaped feed for offline development, tests, and demos.

Generates raw frames in the exact ``RawFrameRecorder`` JSONL format, so the
replay harness treats them identically to a live capture. The generator
encodes known ground truth — regimes, a volatility event, a documented
100 ms depth throttle, and exchange-internal E-T delays — which makes it
useful both for unit tests (does the analysis recover what was put in?)
and for demonstrating the pipeline without an AWS deployment.

Honesty note: any artifact produced from this generator is labelled
``venue=sim:binance-futures`` and must never be presented as a real venue
measurement.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT")

# Regime -> messages/second across all streams of one symbol.
_REGIME_RATES = {"quiet": 12.0, "busy": 45.0, "volatile": 130.0}


def _regime_at(minute: float) -> str:
    """Planted demo schedule: quiet open, busy midday, volatility event
    at minutes 90-110 (a stand-in for a real market event), quiet close.
    The analysis must recover these regimes from the data alone."""
    if 90 <= minute < 110:
        return "volatile"
    if 50 <= minute < 90:
        return "busy"
    return "quiet"


def generate(
    path: str | Path,
    minutes: float = 180.0,
    seed: int = 7,
    start_ms: int = 1_788_000_000_000,
) -> dict:
    """Write a synthetic raw-frames log; return ground-truth metadata."""
    rng = np.random.default_rng(seed)
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    out = open(path, "w")
    n_written = 0
    t_ms = float(start_ms)          # exchange clock (E/T domain)
    local_ns = start_ms * 1_000_000  # collector clock, starts aligned
    clock_drift_ns_per_s = 2_000     # our clock drifts +2 us/s vs exchange
    end_ms = start_ms + minutes * 60_000

    stats = {"frames": 0, "by_stream": {}, "by_regime": {}}

    while t_ms < end_ms:
        minute = (t_ms - start_ms) / 60_000
        regime = _regime_at(minute)
        rate = _REGIME_RATES[regime] * len(SYMBOLS)
        dt_ms = rng.exponential(1000.0 / rate)
        t_ms += dt_ms
        local_ns += int(dt_ms * 1e6) + int(dt_ms * clock_drift_ns_per_s / 1000.0)

        sym = SYMBOLS[rng.integers(0, len(SYMBOLS))]
        r = rng.random()
        stream = "aggTrade" if r < 0.45 else ("bookTicker" if r < 0.80 else "depth")

        # Exchange-internal handling delay E-T: lognormal, heavier when busy.
        sigma = {"quiet": 0.35, "busy": 0.55, "volatile": 0.8}[regime]
        median_us = {"quiet": 600.0, "busy": 2000.0, "volatile": 8000.0}[regime]
        e_minus_t_ms = float(rng.lognormal(np.log(median_us), sigma)) / 1000.0

        E = int(t_ms)
        T = int(round(E - e_minus_t_ms))

        if stream == "aggTrade":
            data = {"e": "aggTrade", "E": E, "T": T, "s": sym,
                    "p": f"{rng.uniform(90, 110):.2f}", "q": f"{rng.uniform(0.01, 2):.4f}"}
            stream_name = f"{sym.lower()}@aggTrade"
        elif stream == "bookTicker":
            data = {"e": "bookTicker", "E": E, "T": T, "s": sym,
                    "b": f"{rng.uniform(90, 100):.2f}", "a": f"{rng.uniform(100, 110):.2f}"}
            stream_name = f"{sym.lower()}@bookTicker"
        else:
            # Documented throttle artifact: depth events align to 100 ms
            # boundaries. A correct analysis must attribute this to the
            # stream throttle, not to the matching engine. T is recomputed
            # from the aligned E so E-T stays a clean exchange-internal delay.
            E = int(round(E / 100.0) * 100)
            T = int(round(E - e_minus_t_ms))
            data = {"e": "depthUpdate", "E": E, "T": T, "s": sym,
                    "U": int(E), "u": int(E) + 1,
                    "b": [[f"{rng.uniform(90, 100):.2f}", "1"]],
                    "a": [[f"{rng.uniform(100, 110):.2f}", "1"]]}
            stream_name = f"{sym.lower()}@depth@100ms"

        frame = {
            "recv_monotonic_ns": int(local_ns),
            "local_recv_ns": int(local_ns),
            "payload": json.dumps({"stream": stream_name, "data": data}, separators=(",", ":")),
        }
        out.write(json.dumps(frame) + "\n")
        n_written += 1
        stats["by_stream"][stream] = stats["by_stream"].get(stream, 0) + 1
        stats["by_regime"][regime] = stats["by_regime"].get(regime, 0) + 1

    out.close()
    stats["frames"] = n_written
    stats["minutes"] = minutes
    stats["seed"] = seed
    return stats
