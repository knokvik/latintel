"""Run EXP-001 (parser benchmark) on a raw-frames log.

The planned n is derived, not asserted: enough frames that the p50 parse
-latency CI half-width is well under the registered minimum effect
(500 ns). With per-frame timing on n >= 20k frames, order-statistic CIs
on p50 are far tighter than that; the power note records the derivation.

Usage: PYTHONPATH=src python scripts/run_experiment.py \
    --raw data/demo/raw_frames.jsonl --n 20000 --out data/demo/derived
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from latintel.experiments import exp001_parser

POWER_NOTE = (
    "n >= 20,000 frames gives order-statistic CI half-widths on p50 parse "
    "time far below the 500 ns minimum registered effect (per-frame timing, "
    "n^(-1/2) scaling); parse latency is a client-side quantity, so the "
    "relevant rate is frames available, not exchange message rate."
)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="data/demo/raw_frames.jsonl")
    ap.add_argument("--n", type=int, default=20_000)
    ap.add_argument("--out", default="data/demo/derived")
    args = ap.parse_args()

    result = exp001_parser.run(args.raw, planned_n=args.n,
                               power_note=POWER_NOTE, out_dir=args.out)
    print(result.verdict)
    for arm, m in result.metrics.items():
        print(f"  {arm:7s} p50 {m['p50_ns'][0]:8.1f} ns  p99 {m['p99_ns'][0]:8.1f} ns")


if __name__ == "__main__":
    main()
