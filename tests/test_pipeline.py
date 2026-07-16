"""Pipeline tests: the analysis must recover what the generator plants."""

import numpy as np
import pandas as pd
import pytest

from latintel.analysis.anomalies import detect_throttle_alignment, flag_anomalous_buckets
from latintel.analysis.regimes import assign_regimes, bucket_rates, regime_quantiles
from latintel.collectors.binance_futures import BinanceFuturesCollector
from latintel.collectors.replay import ReplayCollector, iter_raw_frames
from latintel.experiments.harness import PreRegistration, check_stopping_rule
from latintel.parse.parsers import PARSERS
from latintel.sim.synthetic_feed import generate
from latintel.store import Store


@pytest.fixture(scope="module")
def small_capture(tmp_path_factory):
    """A 3-minute synthetic capture, replayed through the real code path."""
    d = tmp_path_factory.mktemp("cap")
    raw = d / "raw.jsonl"
    generate(raw, minutes=3.0, seed=11)
    live = BinanceFuturesCollector(symbols=["BTCUSDT"], region="test")
    replay = ReplayCollector(raw, venue="sim:test", normalize=live.normalize)
    store = Store(d / "store")
    batch = []
    for ev in replay.events(pacing="asap"):
        batch.append(ev.row())
    store.append(batch)
    store.refresh()
    yield store, raw
    store.close()


class TestEndToEnd:
    def test_event_count_and_modalities(self, small_capture):
        store, raw = small_capture
        n_frames = sum(1 for _ in iter_raw_frames(raw))
        n_events = store.df("SELECT count(*) AS n FROM events")["n"][0]
        assert n_events == n_frames
        mod = store.df("SELECT * FROM latency_modalities LIMIT 10")
        assert {"e_minus_t_ms", "apparent_latency_ms",
                "clock_error_bound_ms"} <= set(mod.columns)

    def test_every_record_carries_clock_budget(self, small_capture):
        store, _ = small_capture
        row = store.df(
            "SELECT count_if(clock_error_bound_ns IS NULL) AS missing FROM events"
        )
        assert row["missing"][0] == 0

    def test_throttle_detector_fires_on_planted_depth(self, small_capture):
        store, _ = small_capture
        depth = store.df("SELECT event_time_ms FROM events WHERE stream='depth'")
        res = detect_throttle_alignment(depth)
        assert res["is_throttled"]
        assert res["aligned_fraction"] > 0.95

    def test_et_never_negative(self, small_capture):
        store, _ = small_capture
        bad = store.df(
            "SELECT count(*) AS n FROM latency_modalities WHERE e_minus_t_ms < 0"
        )
        assert bad["n"][0] == 0


class TestParsers:
    def test_arms_agree_on_normalization(self, small_capture):
        _, raw = small_capture
        frames = [f["payload"].encode() for f in iter_raw_frames(raw)][:200]
        for f in frames:
            results = {name: fn(f) for name, fn in PARSERS.items()}
            normalized = {r[1:] for r in results.values()}
            assert len(normalized) == 1, f"parser arms disagree: {results}"
            sym, E, T = next(iter(normalized))
            assert sym and E > 0 and T is not None and T <= E


class TestHarness:
    def test_stopping_rule_refuses_partial_sample(self):
        with pytest.raises(RuntimeError, match="stopping rule"):
            check_stopping_rule(planned_n=1_000, observed_n=999)
        check_stopping_rule(1_000, 1_000)  # no raise

    def test_preregistration_is_frozen(self, tmp_path):
        pre = PreRegistration(
            exp_id="T-001", title="t", hypothesis="h",
            predicted_direction="d", min_effect="m", planned_n=10,
            power_note="p", artifact_controls=["c"],
        )
        with pytest.raises(Exception):
            pre.planned_n = 999  # frozen dataclass
        pre.save(tmp_path / "pre.json")
        assert (tmp_path / "pre.json").exists()


class TestRegimes:
    def _planted_modalities(self) -> pd.DataFrame:
        """Three planted regimes; the slicer must order them correctly."""
        rng = np.random.default_rng(9)
        rows = []
        base = 1_788_000_000_000
        for minute in range(90):
            regime = "low" if minute < 30 else ("mid" if minute < 60 else "high")
            rate = {"low": 20, "mid": 100, "high": 400}[regime]
            median = {"low": 1.0, "mid": 3.0, "high": 9.0}[regime]
            for _ in range(rate):
                rows.append({
                    "event_time_ms": base + minute * 60_000 + int(rng.integers(0, 60_000)),
                    "e_minus_t_ms": float(rng.lognormal(np.log(median), 0.4)),
                    "apparent_latency_ms": np.nan,
                    "clock_error_bound_ms": 0.04,
                    "clock_source": "test",
                })
        return pd.DataFrame(rows)

    def test_tercile_slicing_recovers_ordering(self):
        mod = self._planted_modalities()
        rates = assign_regimes(bucket_rates(mod))
        rq = regime_quantiles(mod, rates, n_boot=100).set_index("regime")
        assert rq.loc["low", "p99"] < rq.loc["mid", "p99"] < rq.loc["high", "p99"]

    def test_anomaly_flags_high_regime_only(self):
        mod = self._planted_modalities()
        an = flag_anomalous_buckets(mod, n_boot=100)
        flagged = set(an.loc[an["anomalous"], "bucket"] - an["bucket"].min())
        assert flagged, "expected some anomalous buckets"
        assert all(b >= 55 for b in flagged), flagged  # only the high regime
