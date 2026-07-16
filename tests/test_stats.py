"""Stats layer: verified against known distributions and the design doc's
published numbers (lognormal median 1 ms, sigma 0.6 model)."""

import numpy as np
import pytest

from latintel.stats.bootstrap import block_bootstrap_ci, default_block_len
from latintel.stats.distmath import binom_cdf
from latintel.stats.ess import ar1_rho, effective_n, z_inflation
from latintel.stats.power import (
    LognormalModel,
    asymptotic_ci_halfwidth,
    required_n,
    trial_duration_s,
)
from latintel.stats.quantiles import harrell_davis, order_statistic_ci


class TestQuantileCI:
    def test_contains_true_quantile(self):
        rng = np.random.default_rng(42)
        x = rng.lognormal(0, 0.6, 5_000)
        pt, lo, hi = order_statistic_ci(x, 0.99)
        true_q = np.exp(0.6 * 2.3263)  # lognormal p99
        assert lo <= true_q <= hi
        assert lo <= pt <= hi

    def test_ci_narrows_with_n(self):
        rng = np.random.default_rng(1)
        small = rng.lognormal(0, 0.6, 1_000)
        large = rng.lognormal(0, 0.6, 100_000)
        w_small = lambda t: t[2] - t[1]
        assert w_small(order_statistic_ci(large, 0.99)) < w_small(order_statistic_ci(small, 0.99))

    def test_harrell_davis_near_empirical(self):
        rng = np.random.default_rng(2)
        x = rng.lognormal(0, 0.6, 2_000)
        hd = harrell_davis(x, 0.5)
        assert abs(hd - np.median(x)) / np.median(x) < 0.1

    def test_binom_cdf_endpoints(self):
        assert binom_cdf(-1, 10, 0.5) == 0.0
        assert binom_cdf(10, 10, 0.5) == 1.0
        assert binom_cdf(5, 10, 0.5) == pytest.approx(0.623, abs=1e-3)


class TestBootstrap:
    def test_block_bootstrap_contains_truth_on_ar1(self):
        # AR(1) series with rho=0.7: block bootstrap CI must still cover the
        # true quantile (i.i.d. intervals would be overconfident).
        rng = np.random.default_rng(3)
        n = 20_000
        e = rng.lognormal(0, 0.6, n)
        x = np.empty(n)
        x[0] = e[0]
        for i in range(1, n):
            x[i] = 0.7 * x[i - 1] + e[i]
        pt, lo, hi = block_bootstrap_ci(
            x, lambda a: float(np.quantile(a, 0.99)), n_boot=300, seed=5
        )
        true_q = np.quantile(x, 0.99)
        assert lo <= true_q <= hi
        assert default_block_len(n) == int(np.ceil(n ** (1 / 3)))


class TestESS:
    @pytest.mark.parametrize(
        "rho,expected", [(0.3, 1.36), (0.5, 1.73), (0.7, 2.38), (0.9, 4.36)]
    )
    def test_z_inflation_matches_published_table(self, rho, expected):
        assert z_inflation(rho) == pytest.approx(expected, abs=0.01)

    def test_effective_n(self):
        assert effective_n(1000, 0.5) == pytest.approx(1000 / 3)

    def test_ar1_rho_recovers_planted(self):
        rng = np.random.default_rng(4)
        n = 10_000
        e = rng.normal(size=n)
        x = np.empty(n)
        x[0] = e[0]
        for i in range(1, n):
            x[i] = 0.6 * x[i - 1] + e[i]
        assert ar1_rho(x) == pytest.approx(0.6, abs=0.03)


class TestPower:
    MODEL = LognormalModel.from_median_sigma(1.0, 0.6)

    @pytest.mark.parametrize(
        "q,n,expected_pct",
        [(0.99, 10_000, 4.4), (0.99, 100_000, 1.4),
         (0.999, 10_000, 11.0), (0.999, 100_000, 3.5)],
    )
    def test_halfwidths_match_design_doc(self, q, n, expected_pct):
        h = asymptotic_ci_halfwidth(self.MODEL, q, n)
        xi = self.MODEL.quantile(q)
        assert 100 * h / xi == pytest.approx(expected_pct, abs=0.3)

    def test_required_n_monotone_in_tail(self):
        assert required_n(self.MODEL, 0.999, 0.025) > required_n(self.MODEL, 0.99, 0.025)

    def test_trial_duration_uses_measured_rate(self):
        assert trial_duration_s(36_000, 10.0) == pytest.approx(3_600.0)
        with pytest.raises(ValueError):
            trial_duration_s(100, 0.0)
