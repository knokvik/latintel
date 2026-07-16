"""Build the bundled demo dataset end-to-end.

Synthetic feed (known ground truth) -> raw-frame log -> replay through the
identical collector code -> Parquet store -> derived modality table ->
analysis tables -> data/demo/derived/*.parquet + dataset_meta.json.

Everything produced here is labelled venue=sim:binance-futures. It exists
to demonstrate the pipeline offline and to regression-test the analysis
against known ground truth; it is never a venue measurement.

Usage: PYTHONPATH=src python scripts/build_demo_dataset.py [--minutes 180]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from latintel.collectors.binance_futures import BinanceFuturesCollector
from latintel.collectors.replay import ReplayCollector
from latintel.sim.synthetic_feed import generate
from latintel.store import Store
from latintel.analysis.et_analysis import et_by_symbol_hour, apparent_latency_summary
from latintel.analysis.regimes import bucket_rates, assign_regimes, regime_quantiles
from latintel.analysis.anomalies import flag_anomalous_buckets, detect_throttle_alignment


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=float, default=180.0)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="data/demo")
    args = ap.parse_args()

    out = Path(args.out)
    raw_path = out / "raw_frames.jsonl"
    print(f"[1/5] generating synthetic feed ({args.minutes} min, seed {args.seed})")
    stats = generate(raw_path, minutes=args.minutes, seed=args.seed)
    print(f"      {stats['frames']} frames: {stats['by_stream']}")

    print("[2/5] replaying through collector code into the store")
    live = BinanceFuturesCollector(symbols=["BTCUSDT"], region="replay")  # normalize only
    replay = ReplayCollector(raw_path, venue="sim:binance-futures",
                             normalize=live.normalize, region="replay")
    store = Store(out)
    batch, total = [], 0
    for ev in replay.events(pacing="asap"):
        batch.append(ev.row())
        if len(batch) >= 5_000:
            total += store.append(batch)
            batch = []
    total += store.append(batch)
    store.refresh()
    print(f"      {total} events stored")

    print("[3/5] deriving modalities + analysis tables")
    mod = store.df("SELECT * FROM latency_modalities")
    derived = out / "derived"
    derived.mkdir(parents=True, exist_ok=True)

    et = et_by_symbol_hour(mod)
    rates = assign_regimes(bucket_rates(mod))
    rq = regime_quantiles(mod, rates)
    an = flag_anomalous_buckets(mod)
    ap_sum = apparent_latency_summary(mod)

    store.con.register("_et", et); store.con.execute(f"COPY _et TO '{derived}/et_by_symbol_hour.parquet' (FORMAT PARQUET)")
    store.con.register("_rates", rates); store.con.execute(f"COPY _rates TO '{derived}/bucket_rates.parquet' (FORMAT PARQUET)")
    store.con.register("_rq", rq); store.con.execute(f"COPY _rq TO '{derived}/regime_quantiles.parquet' (FORMAT PARQUET)")
    store.con.register("_an", an); store.con.execute(f"COPY _an TO '{derived}/anomalous_buckets.parquet' (FORMAT PARQUET)")
    store.con.register("_ap", ap_sum); store.con.execute(f"COPY _ap TO '{derived}/apparent_summary.parquet' (FORMAT PARQUET)")

    print("[4/5] artifact control: depth-stream throttle alignment")
    depth = store.df("SELECT event_time_ms FROM events WHERE stream='depth'")
    throttle = detect_throttle_alignment(depth)
    print(f"      {throttle['interpretation']}")

    print("[5/5] dataset metadata")
    meta = {
        "venue": "sim:binance-futures",
        "region": "replay",
        "capture_id": replay.ctx.capture_id,
        "clock_error_bound_ms": replay.ctx.clock_error_bound_ns / 1e6,
        "clock_source": replay.ctx.clock_source,
        "frames": total,
        "generator": stats,
        "throttle_control": throttle,
        "honesty_note": (
            "Simulated feed with known ground truth, replayed through the "
            "identical collector code. Demonstrates the pipeline offline; "
            "not a venue measurement."
        ),
    }
    (derived / "dataset_meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    store.close()
    print("done ->", out)


if __name__ == "__main__":
    main()
