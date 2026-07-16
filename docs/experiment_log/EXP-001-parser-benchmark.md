# EXP-001 — Parser benchmark: stdlib json vs orjson vs msgspec

**Status:** completed (on the bundled replay corpus) · **Registered before
outcomes were inspected:** yes (`data/demo/derived/EXP-001_preregistration.json`)

## Pre-registration

- **Hypothesis:** orjson parses Binance futures combined-stream frames ≥ 2×
  faster than stdlib json at p50; msgspec (schema-aided decode) is within
  20% of orjson.
- **Predicted direction:** orjson < stdlib; msgspec ≈ orjson (lower is better).
- **Minimum effect worth caring about:** 500 ns/frame at p50. Below that,
  parser choice is irrelevant at millisecond-scale exchange distances —
  the correct conclusion would be "stop optimizing the parser".
- **Planned n:** 20,000 frames per arm. *Derivation:* order-statistic CI
  half-widths on p50 scale as n^(−1/2); at n = 20k they are far below the
  500 ns registered effect. The relevant rate is frames available (client
  side), not exchange message rate.
- **Stopping rule:** exactly the planned n, no peeking.
- **Artifact controls:** identical recorded input for all arms (replay
  harness property); rotating arm order per frame (i % 3) cancels
  cache-warmth and CPU-frequency drift; timing-call overhead calibrated on
  an empty loop and subtracted; GC disabled during measurement.

## Why this experiment is JD-shaped

"Design and run experiments to measure the impact of changes" — the parser
is the one client-side component whose cost is directly measurable and
directly improvable, and Binance's SBE rollout makes serialization choice a
live exchange-technology question rather than a synthetic one. SBE is the
next arm (Track B), registered rather than stubbed.

## Result

| arm | p50 ns/frame [exact CI] | p99 ns/frame | mean ns/frame |
|---|---|---|---|
| stdlib | 2667 | 4625 | — |
| orjson | 1167 | 1959 | — |
| msgspec | 1000 | 1667 | — |

(Full CI arrays and pairwise block-bootstrap difference intervals:
`data/demo/derived/EXP-001_result.json`. Numbers above are from the run
committed with this repo; re-running `scripts/run_experiment.py`
reproduces them up to machine timing jitter.)

**Verdict: confirmed.** orjson p50 speedup vs stdlib = **2.29×**
(registered ≥ 2×); msgspec within **14.3%** of orjson at p50
(registered ≤ 20%).

## Decision

Adopt msgspec for the hot path (schema-aided decode, fastest p50, strict
types), keep orjson as the generic fallback. The absolute numbers
(~1 µs/frame) also calibrate the attribution budget: parsing is **not** the
collector's bottleneck at ms-scale exchange distances — queueing and
network effects dominate by orders of magnitude, which is itself a finding
about where *not* to optimize.

## Honest caveats

- Measured on the replay corpus (simulated frames). Frame *shapes* match
  production aggTrade/bookTicker/depth payloads; live frames may differ in
  size mix. Re-run on a live capture (`data/live/raw_frames.jsonl`) before
  quoting outside this repo.
- Timing jitter across machines moves absolute ns; the registered *ratios*
  are the durable claim.
