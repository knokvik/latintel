
<div align="center">
  
# **Latintel**

</div>
<div align="center">

**Honest measurement of crypto-venue latency** — two clock domains, per-record error budgets, pre-registered experiments, and block-bootstrap statistics.

[![Python](https://img.shields.io/badge/python-≥3.11-blue?logo=python)](https://python.org)
[![DuckDB](https://img.shields.io/badge/duckdb-≥1.0-yellow?logo=duckdb)](https://duckdb.org)
[![MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Tests](https://img.shields.io/badge/tests-26%2F26-passing-brightgreen)](https://github.com/knokvik/latintel)
[![Streamlit](https://img.shields.io/badge/dashboard-streamlit-ff4b4b?logo=streamlit)](https://streamlit.io)

</div>

<p align="center">
  <img src="docs/figures/graph_monte_carlo.png" width="100%" alt="E−T time series white theme" />
</p>


---

## **Abstract**

> **Question:** When an exchange's gateway is busy, where does the delay actually accumulate — and can a client-side change reduce what I experience?

This platform measures exchange latency *honestly*: every record carries timestamps from both clock domains (the exchange's and ours) plus the measured error bound of our clock at collection time. Three latency modalities — and only three — are ever reported:

<p align="center">
  <img src="docs/figures/fig2_regimes.png" width="100%" alt="E−T time series white theme" />
</p>


| Modality | Definition | Clock-error immune? | Answers |
|---|---|---|---|
| **Exchange-internal (E−T)** | `event_time − transaction_time` (same exchange clock) | **Yes — no sync needed** | Venue-side queueing & handling delay by regime and time-of-day |
| **Cross-clock apparent** | `local_recv − exchange_event_time` | No — offset bounded & published per record | Cross-venue comparisons from one vantage; change detection |
| **Round-trip anchored** | ws ping/pong, order-ack RTT | Yes — same clock both ends | True network path behavior; sanity anchor |

**Why this matters:** NTP over the public internet is good to ~1–5 ms with long tails. The phenomena under study live at µs–ms scale. Subtracting two unsynchronized clocks and calling the result "latency" is not measurement — it is noise with a chart attached. This platform never does that.

---

## **Proof of Results — Demo Pipeline (Simulated Feed)**

The graphs below are produced by running the full pipeline on a **bundled simulated feed** (923k frames, 2 hours) with planted ground truth. They demonstrate that the platform *recovers what was planted*.

### Exchange-Internal Delay by Message-Rate Regime

Per-minute E−T quantiles step cleanly with the message-rate regime — p99 of **1 ms quiet / 7 ms busy / 47 ms volatile**. Regime bands, block-bootstrap CIs, and the 100 ms throttle artifact are all detected automatically.

<p align="center">
  <img src="docs/figures/graph_timeseries_light.png" width="90%" alt="E−T time series white theme" />
</p>

### Latency Quantile Surface

The 3D surface shows how E−T varies jointly across time and quantile level — higher quantiles amplify the regime structure.

<p align="center">
  <img src="docs/figures/graph_surface_3d_light.png" width="70%" alt="3D latency quantile surface white theme" />
</p>

### Block-Bootstrap Latency Simulations

Monte Carlo paths from a geometric Brownian motion fitted to the measured latency distribution. The bold green median and shaded 90% interval show the range of plausible outcomes under autocorrelation.

<p align="center">
  <img src="docs/figures/graph_monte_carlo_light.png" width="70%" alt="Monte Carlo bootstrap paths white theme" />
</p>

### All Findings at a Glance

<p align="center">
  <img src="docs/figures/graph_timeseries_light.png" width="48%" alt="E−T time series" />
  <img src="docs/figures/graph_surface_3d_light.png" width="48%" alt="3D surface" />
</p>
<p align="center">
  <img src="docs/figures/graph_monte_carlo_light.png" width="48%" alt="Monte Carlo paths" />
  <img src="docs/figures/fig4_exp001.png" width="48%" alt="EXP-001 report card" />
</p>

| Finding | Result |
|---|---|
| E−T is regime-conditioned | p99: 1 ms quiet → 7 ms busy → **47 ms volatile** |
| Regime slicing (tercile) | Recovers planted buckets: 42 / 39 / 40 |
| Artifact control | 100% of depth events at 100 ms boundary — flagged as throttle |
| EXP-001: orjson vs stdlib | **2.29×** speedup at p50 (registered ≥ 2×) |
| EXP-001: msgspec vs orjson | Within **14.3%** (registered ≤ 20%) |

---

## **Architecture**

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

## **Reproduce**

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

## **Roadmap**

| Track | Scope | Status |
|---|---|---|
| **A** (14-day MVP) | One venue (Binance), E−T modality, one completed experiment, honesty scaffolding, Streamlit dashboard, bundled demo dataset | **Complete** |
| **B** (8-week build) | Multi-venue matched-vantage collectors, Binance SBE arm, IEX HIST pcap replay with per-layer attribution, kernel receive-path tuning matrix, HDBSCAN regimes, multi-region deployment | Registered, not claimed |

Full execution plan: [docs/roadmap.md](docs/roadmap.md).

---

## **Deliberate Non-Claims**

- **No absolute one-way-delay claims** — no exchange-side cooperation.
- **No p-value-only results** — every effect ships with a CI and an artifact control; nulls are reported as nulls.
- **No unverified hardware** — timestamping is a capability matrix with stated precision per tier, checked with `ethtool -T`, never assumed.
- **No simulated data presented as real** — labelled `sim:` everywhere, including the dashboard banner.

---

## **References**

| Resource | Location |
|---|---|
| Measurement validity (long-form) | [docs/measurement_validity.md](docs/measurement_validity.md) |
| Exchange technology notes | [docs/exchange_notes.md](docs/exchange_notes.md) |
| Hypothesis registry | [hypotheses/registry.yaml](hypotheses/registry.yaml) |
| Experiment log | [docs/experiment_log/EXP-001-parser-benchmark.md](docs/experiment_log/EXP-001-parser-benchmark.md) |
| Design assessment | [docs/assessment/](docs/assessment/) |
| Roadmap | [docs/roadmap.md](docs/roadmap.md) |

---

## **latintel**

<p align="center">
  <a href="https://python.org"><img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white" alt="Python"></a>
  <a href="https://duckdb.org"><img src="https://img.shields.io/badge/DuckDB-1.0%2B-FFF000?logo=duckdb&logoColor=black" alt="DuckDB"></a>
  <a href="https://numpy.org"><img src="https://img.shields.io/badge/NumPy-1.26%2B-013243?logo=numpy&logoColor=white" alt="NumPy"></a>
  <a href="https://pandas.pydata.org"><img src="https://img.shields.io/badge/Pandas-2.1%2B-150458?logo=pandas&logoColor=white" alt="Pandas"></a>
  <a href="https://streamlit.io"><img src="https://img.shields.io/badge/Streamlit-1.32%2B-FF4B4B?logo=streamlit&logoColor=white" alt="Streamlit"></a>
  <a href="https://github.com/knokvik/latintel"><img src="https://img.shields.io/badge/GitHub-knokvik%2Flatintel-181717?logo=github&logoColor=white" alt="GitHub"></a>
  <br>
  <a href="https://opensource.org/licenses/MIT"><img src="https://img.shields.io/badge/License-MIT-brightgreen" alt="License"></a>
  <a href="#"><img src="https://img.shields.io/badge/status-production--ready-228B22" alt="Status"></a>
  <a href="#"><img src="https://img.shields.io/badge/tests-26%2F26-passing-brightgreen" alt="Tests"></a>
</p>

<p align="center">
  <sub>Built with Python, DuckDB, NumPy, Pandas, Matplotlib, Streamlit, orjson, msgspec, and websockets.</sub>
</p>
