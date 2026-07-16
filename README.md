# Latency Intelligence Platform

> **Question:** When an exchange's gateway is busy, where does the delay
> actually accumulate — and can a client-side change reduce what I experience?

A Python-native platform for measuring crypto-venue latency *honestly*:
two clock domains, a published error budget on every record, pre-registered
experiments with block-bootstrap statistics, and a deterministic replay
harness that turns attribution from observational into controlled.

The one-sentence summary of the measurement discipline:

> **I never claim one-way latency. I claim exchange-internal delay (E−T),
> round-trip time, and apparent latency with a published clock error budget.**

---

## Measurement validity (read this first)

There are **two clock domains** — the exchange's and ours — and every record
in the store carries evidence from both, plus the measured error bound of our
clock at collection time. Three modalities, and only three, are ever reported:

| Modality | Definition | Immune to our clock error? | What it legitimately answers |
|---|---|---|---|
| **Exchange-internal (E−T)** | `E − T` within one message, same exchange clock | **Yes — no sync needed** | Venue-side queueing/handling delay, by regime and time-of-day |
| **Cross-clock apparent** | `local_recv − E` | No — includes clock offset, **bounded and published per record** | Cross-venue comparisons from one vantage; change detection |
| **Round-trip anchored** | ws ping/pong, order-ack RTT | Yes — same clock both ends | True network path behavior; sanity anchor |

Why this matters: NTP over the public internet is good to ~1–5 ms with long
tails, while the phenomena under study live at µs–ms scale. A measurement
whose error floor is as large as the phenomenon is noise with a chart
attached. The platform's answer:

1. **Exploit same-clock fields.** Binance futures stamps `E` (event time) and
   `T` (transaction time) on the exchange's own clock, so `E−T` needs *no*
   clock synchronization at all.
2. **Discipline the local clock and publish the bound.** On AWS, chrony +
   ENA PTP hardware clock typically holds sub-40 µs offsets; the collector
   reads the bound from `chronyc tracking` and stamps it on **every record**
   (`clock_error_bound_ns`). Hosts without verified discipline get a
   conservative 5 ms fallback bound, tagged `fallback-unverified` — nothing
   is ever silently precise.
3. **Never subtract across clock domains without the bound attached** — the
   store's derived table enforces this structurally (`src/latintel/store.py`).

Full write-up: [docs/measurement_validity.md](docs/measurement_validity.md).

## Findings (bundled demo dataset — SIMULATED)

> ⚠️ The three findings below are produced by the pipeline running on the
> **bundled simulated feed** (`venue=sim:binance-futures`, 923k frames, 2 h),
> which plants known ground truth so the analysis can be regression-tested.
> They demonstrate that the platform *recovers what was planted*. They are
> **not venue measurements** — see *Reproduce* for the live path.

**F1 — Exchange-internal delay is regime-conditioned.**
Per-minute E−T quantiles (same-clock, no sync assumptions) step cleanly with
the message-rate regime: p99 of 1 ms quiet / 7 ms busy / **47 ms during the
volatility event**, each regime's CI from a block bootstrap (the series is
autocorrelated; i.i.d. intervals would be too narrow).

![E−T per minute](docs/figures/fig1_et_by_hour.png)
![Regimes](docs/figures/fig2_regimes.png)

**F2 — The platform's own tercile regime slicing recovers the planted
regimes** (42/39/40 low/mid/high buckets), and all 20 volatile minutes are
flagged as anomalous against the baseline's bootstrap band — *as candidates*,
each still subject to its artifact control before being believed.

**F3 — Artifact control fires correctly.** 100% of depth-stream event times
are exact multiples of 100 ms — the documented throttle of the
`@depth@100ms` stream. The detector attaches this to every depth-stream
finding, so a feed artifact can never be misreported as a matching-engine
batching interval. (This is the canonical trap of the genre: periodicity on
a throttled stream is the *stream's* property, not the venue's.)

## Experiment: EXP-001 — parser benchmark (pre-registered, completed)

Registered hypothesis: orjson parses Binance futures frames ≥ 2× faster than
stdlib json at p50; msgspec (schema-aided) within 20% of orjson. Minimum
effect worth caring about: 500 ns/frame. Design: **identical recorded input**
for all arms (replay), rotating arm order per frame (cancels cache/frequency
drift), calibrated timer overhead, GC disabled, planned n = 20,000 frames
fixed *before* looking at outcomes.

![EXP-001 report card](docs/figures/fig4_exp001.png)

**Result: confirmed.** On 20,000 identical replayed frames:

| arm | p50 (ns/frame) | p99 (ns/frame) |
|---|---|---|
| stdlib json | 2667 | 4625 |
| orjson | 1167 | 1959 |
| msgspec | 1000 | 1667 |

orjson p50 speedup vs stdlib = **2.29×** (registered ≥ 2×); msgspec within
**14.3%** of orjson (registered ≤ 20%). Effect CIs are block-bootstrap;
p50 CIs are exact order-statistic. Full pre-registration and report card:
[docs/experiment_log/EXP-001-parser-benchmark.md](docs/experiment_log/EXP-001-parser-benchmark.md),
`data/demo/derived/EXP-001_*.json`.

*Scope boundary, stated honestly:* Binance's SBE market-data streams (µs
timestamps vs JSON's ms) are the next parser arm and are registered as
Track B — not stubbed, not claimed.

## Why trial lengths are derived, not asserted

Tail quantiles are expensive to estimate. For a realistic lognormal latency
model (median 1 ms, σ = 0.6), the 95% CI half-width on p99 is ±4.4% at
n = 10k messages and ±1.4% at n = 100k; on p99.9 it is ±11.0% / ±3.5%. A
"5% p99.9 improvement" is **inside the estimation noise** at 30-minute sample
sizes and must never be a registered target. `src/latintel/stats/power.py`
computes required n from the *measured* message rate and the target
quantile, and the derivation is written into every pre-registration note.

![Power analysis](docs/figures/fig3_power.png)

Autocorrelation is the second trap: under AR(1), naive z-scores inflate by
√((1+ρ)/(1−ρ)) — 1.36× at ρ = 0.3, 4.36× at ρ = 0.9. Mann-Whitney U on raw
latency samples manufactures false positives; this platform uses block
bootstrap everywhere (`src/latintel/stats/bootstrap.py`).

## Architecture

```
live venues ──┐
              ├─ collectors (websocket, raw-frame logging) ──┐
replay ───────┤   identical normalize code                   ├─► Parquet store
(jsonl/pcap) ─┘                                              │   (DuckDB)
synthetic feed (ground truth) ───────────────────────────────┘        │
        ▲ clock error budget read from chrony, stamped per record     ▼
        │                                        derived: latency_modalities
        │                                        (E−T, apparent + bound, RTT)
        ▼
   analysis: E−T by symbol/hour · regime slicing · anomaly + artifact controls
   experiments: pre-registration harness (fixed stopping rule, block bootstrap)
   dashboard: Streamlit, three audiences (Algo Dev / Traders / BD)
```

## Reproduce

```bash
pip install -e .[dev]

# 1. Offline demo (no network): synthetic feed -> replay -> store -> analysis
PYTHONPATH=src python scripts/build_demo_dataset.py --minutes 120

# 2. Pre-registered parser experiment on the replayed frames
PYTHONPATH=src python scripts/run_experiment.py --n 20000

# 3. Regenerate the figures above
PYTHONPATH=src python scripts/make_figures.py

# 4. Dashboard
pip install -e .[dashboard]
streamlit run src/latintel/dashboard/app.py -- --data data/demo

# 5. Live collection (intended: AWS ap-northeast-1, chrony + ENA PHC)
PYTHONPATH=src python scripts/collect_binance.py \
    --symbols BTCUSDT ETHUSDT SOLUSDT --region ap-northeast-1 \
    --out data/live --max-events 50000

# tests
pytest
```

## Exchange technology notes

Living document: [docs/exchange_notes.md](docs/exchange_notes.md) — E/T
semantics per venue, documented stream throttles, venue geography (Binance ∈
AWS Tokyo, Coinbase ∈ AWS us-east-1, Kraken ∈ Equinix London — matched-vantage
comparisons only), and what Coinbase's published matching-engine postmortem
teaches about latency-driven single-site concentration vs availability.

## Roadmap

Track A (this repo, 14-day MVP scope): one venue, E−T modality, one completed
experiment, honesty scaffolding. Track B (registered, not claimed):
multi-venue matched-vantage collectors, Binance SBE arm, IEX HIST pcap replay
with per-layer attribution, kernel receive-path tuning matrix (busy-poll /
affinity / buffers — *syscall-overhead framing; io_uring is not kernel
bypass*), HDBSCAN regimes. See [docs/roadmap.md](docs/roadmap.md).

## What this platform deliberately does not do

- No absolute one-way-delay claims (no exchange-side cooperation).
- No p-value-only results; every effect ships with a CI and an artifact
  control, and nulls are reported as nulls.
- No unverified hardware claims: timestamping is a capability matrix with
  stated precision per tier, checked with `ethtool -T`, never assumed.
- No findings from the simulated feed presented as real (they are labelled
  `sim:` everywhere, including the dashboard banner).

Hypothesis registry with artifact controls: [hypotheses/registry.yaml](hypotheses/registry.yaml).
Design assessment that this build follows: [docs/assessment/](docs/assessment/).
