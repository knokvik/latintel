# Latency Intelligence Platform

> **A measurement discipline, not just a chart.**  
> Two clock domains. Per-record error budget. Pre-registered experiments.
> Block-bootstrap statistics. Deterministic replay.  
> Three latency modalities, clearly separated — one-way delay is never claimed.

---

## The Honesty Standard

Every latency number in this platform carries evidence from both clock
domains — the exchange's and ours — plus the measured error bound of our
clock at collection time. Three modalities, and only three, are ever reported:

| Modality | Definition | Clock-error immune? | Answers |
|---|---|---|---|
| **Exchange-internal (E−T)** | `event_time − transaction_time` (same exchange clock) | **Yes — no sync needed** | Venue-side queueing & handling delay by regime and time-of-day |
| **Cross-clock apparent** | `local_recv − exchange_event_time` | No — offset bounded & published per record | Cross-venue comparisons from one vantage; change detection |
| **Round-trip anchored** | ws ping/pong, order-ack RTT | Yes — same clock both ends | True network path behavior; sanity anchor |

> **Why this matters:** NTP over the public internet is good to ~1–5 ms with
> long tails. The phenomena under study live at µs–ms scale. Subtracting two
> unsynchronized clocks and calling the result "latency" is not measurement —
> it is noise with a chart attached.

The platform's answer:
- **Exploit same-clock fields.** Binance futures stamps `E` and `T` on the
  exchange's own clock — `E−T` needs no synchronization at all.
- **Discipline the local clock and publish the bound.** On AWS, chrony + ENA
  PTP hardware clock holds sub-40 µs offsets. The bound is stamped on
  **every record** (`clock_error_bound_ns`). Unverified hosts get a
  conservative 5 ms fallback, tagged `fallback-unverified`.
- **Never subtract across clock domains without the bound attached.** The
  store's derived table enforces this structurally.

Full write-up: [docs/measurement_validity.md](docs/measurement_validity.md).

---

## Platform Visualizations

<p float="left">
  <img src="docs/figures/graph_timeseries.png" width="49%" alt="E−T time series" />
  <img src="docs/figures/graph_surface_3d.png" width="49%" alt="3D latency quantile surface" />
</p>
<p float="left">
  <img src="docs/figures/graph_monte_carlo.png" width="49%" alt="Monte Carlo bootstrap paths" />
  <img src="docs/figures/fig4_exp001.png" width="49%" alt="EXP-001 parser benchmark" />
</p>

*Dark-theme quant workstation visualizations (left: E−T regime time series,
3D latency quantile surface; right: block-bootstrap Monte Carlo paths,
EXP-001 report card). Light-theme variants are also available in
`docs/figures/graph_*_light.png`.*

---

## Findings on the Simulated Demo Feed

> The results below are from the **bundled simulated feed**
> (`venue=sim:binance-futures`, 923k frames, 2 hours), which plants known
> ground truth so the pipeline can be regression-tested. These demonstrate
> that the platform *recovers what was planted*. They are **not venue
> measurements**.

### F1 — Exchange-internal delay is regime-conditioned

Per-minute E−T quantiles step cleanly with the message-rate regime — p99 of
**1 ms quiet / 7 ms busy / 47 ms during the volatility event**. Each
regime's CI comes from a block bootstrap (the series is autocorrelated;
i.i.d. intervals would be too narrow).

![E−T per minute with regime bands](docs/figures/fig1_et_by_hour.png)
![Regime quantile bar chart](docs/figures/fig2_regimes.png)

### F2 — Tercile regime slicing recovers planted regimes

The platform's data-driven tercile slicing correctly recovers
42/39/40 low/mid/high buckets. All 20 volatile minutes are flagged as
anomalous against the baseline's bootstrap band — each one still subject to
its artifact control before being believed.

### F3 — Artifact control fires correctly

100% of depth-stream event times are exact multiples of 100 ms — the
documented throttle of the `@depth@100ms` stream. The detector attaches
this to every depth-stream finding, so a feed artifact can never be
misreported as a matching-engine batching interval. This is the canonical
trap of the genre: periodicity on a throttled stream is the *stream's*
property, not the venue's.

---

## Experiment: EXP-001 — Parser Benchmark

**Hypothesis (pre-registered):** orjson ≥ 2× faster than stdlib json at p50;
msgspec (schema-aided) within 20% of orjson. Minimum effect worth caring
about: 500 ns/frame. **Design:** identical recorded input for all arms
(replay), rotating arm order per frame (cancels cache/frequency drift),
calibrated timer overhead, GC disabled, planned n = 20,000 fixed before
outcomes inspected.

![EXP-001 report card](docs/figures/fig4_exp001.png)

### Results

| Arm | p50 (ns/frame) | p99 (ns/frame) |
|---|---|---|
| stdlib json | 2,667 | 4,084 |
| orjson | 1,167 | 1,834 |
| msgspec | 1,000 | 1,625 |

**Verdict: confirmed.**  
- orjson p50 speedup vs stdlib = **2.29×** (registered ≥ 2×)  
- msgspec within **14.3%** of orjson (registered ≤ 20%)  
- Effect CIs are block-bootstrap; p50 CIs are exact order-statistic

Full write-up: [docs/experiment_log/EXP-001-parser-benchmark.md](docs/experiment_log/EXP-001-parser-benchmark.md)  
Pre-registration + results: `data/demo/derived/EXP-001_*.json`

*Scope boundary:* Binance's SBE market-data streams (µs timestamps vs JSON's
ms) are Track B — registered, not stubbed, not claimed.

---

## Why Trial Lengths Are Derived, Not Asserted

Tail quantiles are expensive to estimate. For a realistic lognormal latency
model (median 1 ms, σ = 0.6), the 95% CI half-width on p99 is ±4.4% at
n = 10k messages and ±1.4% at n = 100k; on p99.9 it is ±11.0% / ±3.5%. A
"5% p99.9 improvement" is **inside the estimation noise** at 30-minute
sample sizes and must never be a registered target.

`src/latintel/stats/power.py` computes required n from the *measured*
message rate and the target quantile. The derivation is written into every
pre-registration note.

![Power analysis](docs/figures/fig3_power.png)

Autocorrelation is the second trap: under AR(1), naive z-scores inflate by
√((1+ρ)/(1−ρ)) — 1.36× at ρ = 0.3, 4.36× at ρ = 0.9. Mann-Whitney U on
raw latency samples manufactures false positives. This platform uses block
bootstrap everywhere (`src/latintel/stats/bootstrap.py`).

---

## Architecture

```
Live venue (Binance wss) ──┐
                            ├── Collector (websocket + normalize) ──┐
Replay (JSONL log) ────────┤   identical normalize() code          ├──► Parquet Store
                            │                                       │     (DuckDB)
Synthetic feed (generator) ─┘                                       │
         ▲                                                          │
         │ clock_error_bound_ns stamped on every record             ▼
         │ from chronyc or fallback              ┌────────────────────────┐
         │                                       │ latency_modalities    │
         │                                       │ (E−T, apparent, RTT)  │
         │                                       └──────────┬─────────────┘
         ▼                                                  ▼
   ┌──────────────────┐                          ┌────────────────────┐
   │ Analysis layer   │                          │ Experiment harness │
   │ - E−T by symbol  │                          │ - pre-registration  │
   │ - regime slicing │                          │ - fixed stopping    │
   │ - anomaly detect │                          │ - block-bootstrap   │
   │ - artifact ctrl  │                          │   effect CIs        │
   └──────────────────┘                          └────────────────────┘
         │                                                  │
         ▼                                                  ▼
   ┌────────────────────────────────────────────────────────────┐
   │ Streamlit Dashboard — three audiences:                     │
   │ Algorithm Developers | Traders | Business Development      │
   └────────────────────────────────────────────────────────────┘
```

---

## Reproduce

```bash
# Install (Python ≥ 3.11)
pip install -e ".[dev]"

# 1. Offline demo — synthetic feed → replay → store → analysis
PYTHONPATH=src python scripts/build_demo_dataset.py --minutes 120

# 2. Pre-registered parser experiment on replayed frames
PYTHONPATH=src python scripts/run_experiment.py --n 20000

# 3. Regenerate figures
PYTHONPATH=src python scripts/make_figures.py

# 4. Dashboard
pip install -e ".[dashboard]"
streamlit run src/latintel/dashboard/app.py -- --data data/demo

# 5. Live collection (AWS ap-northeast-1 with chrony + ENA PHC)
PYTHONPATH=src python scripts/collect_binance.py \
    --symbols BTCUSDT ETHUSDT SOLUSDT --region ap-northeast-1 \
    --out data/live --max-events 50000

# Tests
pytest
```

---

## Roadmap

| Track | Scope | Status |
|---|---|---|
| **A** (14-day MVP) | One venue (Binance), E−T modality, one completed experiment, honesty scaffolding, Streamlit dashboard, bundled demo dataset | **Complete** |
| **B** (8-week build) | Multi-venue matched-vantage collectors, Binance SBE arm, IEX HIST pcap replay with per-layer attribution, kernel receive-path tuning matrix, HDBSCAN regimes, multi-region deployment | Registered, not claimed |

See [docs/roadmap.md](docs/roadmap.md) for full execution plan.

---

## Deliberate Non-Claims

- **No absolute one-way-delay claims** — no exchange-side cooperation.
- **No p-value-only results** — every effect ships with a CI and an artifact
  control; nulls are reported as nulls.
- **No unverified hardware** — timestamping is a capability matrix with
  stated precision per tier, checked with `ethtool -T`, never assumed.
- **No simulated data presented as real** — labelled `sim:` everywhere,
  including the dashboard banner.

---

## References

| Resource | Location |
|---|---|
| Measurement validity (long-form) | [docs/measurement_validity.md](docs/measurement_validity.md) |
| Exchange technology notes | [docs/exchange_notes.md](docs/exchange_notes.md) |
| Hypothesis registry | [hypotheses/registry.yaml](hypotheses/registry.yaml) |
| Experiment log | [docs/experiment_log/EXP-001-parser-benchmark.md](docs/experiment_log/EXP-001-parser-benchmark.md) |
| Design assessment | [docs/assessment/](docs/assessment/) |
| Roadmap | [docs/roadmap.md](docs/roadmap.md)
