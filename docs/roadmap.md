# Roadmap — Track A (14-day MVP) and Track B (8-week build)

The checkpoint discipline: Track A's only job is three defensible findings
and one completed experiment. After day 14, marginal hours go to interview
prep, not features. Track B completes the platform and doubles as a
re-application asset.

Definition of done per component (both tracks): a measurement, a confidence
interval or error bound, and a paragraph of interpretation. A component
without all three does not ship — collectors must not multiply while
findings never materialize.

## Track A — MVP (this repo)

| Days | Deliverable | Status |
|---|---|---|
| 1–3 | Binance USDⓈ-M collector (aggTrade + bookTicker + depth), E/T + local timestamps, chrony error bound per batch, raw-frame logging | ✅ built (`collectors/binance_futures.py`, `scripts/collect_binance.py`) |
| 4–6 | First honest measurement memo: E−T by symbol/hour, apparent latency + printed budget, first regime slicing | ✅ built (`analysis/`, derived tables) |
| 7–9 | Parser experiment end-to-end: pre-registration, block bootstrap, effect sizes | ✅ EXP-001 completed (confirmed) |
| 10–11 | Anomaly annotations around market events | ✅ built (`analysis/anomalies.py`) |
| 12–14 | README-as-research-memo + Streamlit v1 (attribution / regime / experiment views) | ✅ built |

Deliberately omitted from Track A (each is a week we did not have):
multi-venue collection, HDBSCAN clustering, kernel-tuning matrix. What was
*not* omitted: the honesty scaffolding (clock budget, artifact controls,
power notes) — the scaffolding is the differentiation.

## Track B — full build (registered, not claimed)

| Weeks | Deliverable | Notes |
|---|---|---|
| 3–4 | Coinbase + Kraken collectors; us-east-1 vantage instance | enables matched-vantage scorecard + geography study (H-004) |
| 4–5 | Binance SBE arm of the parser experiment; IEX HIST pcap replay harness with per-layer attribution waterfall | SBE: µs vs ms timestamps is a finding by itself; pcap replay makes attribution deterministic |
| 6–7 | Kernel receive-path matrix: blocking vs SO_BUSY_POLL vs pinned affinity; socket buffer sizing under burst replay | syscall-overhead framing (H-005); io_uring ≠ kernel bypass |
| 7–8 | HDBSCAN regimes on (rate, depth, trade intensity, vol); venue scorecard with CIs; dashboard v2 with BD view | needs weeks of stored data |

Management practices: weekly written changelog in research-memo style
(what was measured, what surprised, what changed); freeze at component
boundaries when interviews arrive and convert the changelog into talking
points — a paused project with complete findings beats a racing project
with none.
