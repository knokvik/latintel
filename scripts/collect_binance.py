"""Live Binance USDⓈ-M futures collection.

Intended deployment (Track A, days 1-3): a current-generation Nitro spot
instance in ap-northeast-1 with chrony disciplined by the ENA PTP hardware
clock. The collector reads the measured clock error bound from chrony and
stamps it on every record; on any host without verified discipline the
conservative fallback bound is stamped instead, tagged as such.

Example:
    PYTHONPATH=src python scripts/collect_binance.py \
        --symbols BTCUSDT ETHUSDT SOLUSDT \
        --region ap-northeast-1 \
        --out data/live --max-events 50000
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from latintel.collectors.binance_futures import BinanceFuturesCollector
from latintel.store import Store


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--symbols", nargs="+", default=["BTCUSDT", "ETHUSDT", "SOLUSDT"])
    ap.add_argument("--streams", nargs="+", default=["aggTrade", "bookTicker", "depth"])
    ap.add_argument("--depth-ms", type=int, default=100,
                    help="documented throttle class for depth streams (artifact control)")
    ap.add_argument("--region", required=True, help="collector vantage point, e.g. ap-northeast-1")
    ap.add_argument("--out", default="data/live")
    ap.add_argument("--max-events", type=int, default=None)
    args = ap.parse_args()

    out = Path(args.out)
    store = Store(out)
    collector = BinanceFuturesCollector(
        symbols=args.symbols,
        streams=args.streams,
        region=args.region,
        depth_ms=args.depth_ms,
        raw_log=out / "raw_frames.jsonl",  # replay corpus for free
    )
    print(f"capture {collector.ctx.capture_id} | clock bound "
          f"±{collector.ctx.clock_error_bound_ns/1e6:.3f} ms ({collector.ctx.clock_source})")
    print(f"url: {collector.url}")
    collector.run(store.append, max_events=args.max_events)
    store.refresh()
    store.close()


if __name__ == "__main__":
    main()
