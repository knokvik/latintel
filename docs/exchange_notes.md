# Exchange technology notes (living document)

Everything here is a claim the platform depends on, with its status. Two
evidence classes are kept distinct: **[documented]** = vendor/exchange
documentation; **[consensus]** = strong public consensus, not vendor-confirmed.
Verify before reusing; venue infrastructure changes often.

## Venue geography — matched-vantage comparisons only

A cross-venue scorecard from one vantage point mostly re-measures the speed
of light. The 2026 map:

| Venue | Infrastructure | Latency-relevant facts | Status |
|---|---|---|---|
| Binance (spot & futures) | AWS Tokyo (ap-northeast-1) | ~2–3 ms from Tokyo vantage; E/T dual timestamps on futures streams; depth streams throttled 100/250/500 ms; SBE market data + FIX SBE with µs timestamps | [consensus] placement / [documented] streams |
| Coinbase (US spot) | AWS us-east-1, zone use1-az4; matching engine as a Raft cluster in one placement group | Market data "distributed to customers randomly… no intended benefit to being first to subscribe"; May 2026: thermal event in one building killed 3 of 5 matching-engine nodes, lost Raft quorum, ~10 h halt (no automated cross-zone failover) | [documented] |
| Kraken (spot & derivatives) | Equinix London | Published tiers: ~200 µs colo cross-connect / Beeks, ~2 ms AWS London, ~60 ms US, ~140 ms Tokyo | [documented] |
| Hyperliquid (context) | Validators clustered in AWS Tokyo | ~2–3 ms from Tokyo vs ~+200 ms from EU/US — public quantification of vantage dominance | [consensus] |
| BitMEX (context) | Migrated AWS Dublin → Tokyo (Aug 2025) | Liquidity metrics reportedly jumped 180–400% within a month — geography visibly reprices market quality | [consensus] |

Consequence for this platform: collectors run in two regions
(ap-northeast-1, us-east-1) and scorecards are published **per vantage
point**. Cross-region rows demonstrate geography; they are never venue
rankings.

## E/T semantics per venue

| Venue | Same-clock fields | Shape |
|---|---|---|
| Binance futures | `E` event time, `T` transaction time | both in message body; ms on JSON, µs on SBE |
| Bybit | top-level `ts` | per message |
| OKX | string `ts` | inside each data entry |

## Documented stream throttles (the artifact trap)

Binance partial-book depth streams are throttle-batched **by design**:
250 ms / 500 ms / 100 ms update speeds depending on stream variant;
real-time diff-depth is available only on specific streams. Observing
"periodic 100 ms structure" on `@depth@100ms` re-discovers the documented
throttle — it says nothing about the matching engine. The collector records
the exact stream URL, and `analysis/anomalies.py` runs the
throttle-alignment detector automatically on depth streams.

## What Coinbase's postmortem teaches (the JD's "liaise with exchanges" in miniature)

Coinbase operates its matching engine as a Raft cluster pinned to a single
AWS cluster placement group, because "a matching engine that meets the
latency and throughput demands of a serious market cannot tolerate
inter-zone network hops." The May 2026 outage was the direct price of that
choice: a thermal event in one building killed three of five nodes, quorum
was lost, and trading halted for ~10 hours because there was no automated
cross-zone failover. The trade-off — latency-driven single-site
concentration vs availability — is exactly the class of question a Market
Structure Analysis team exists to quantify, and it is why this platform
treats venue architecture reading as part of measurement, not color
commentary.

## IEX (traditional-venue leg, Track B)

Live TOPS requires a Data Subscriber Agreement and connectivity. The
zero-friction artifact is **IEX HIST**: free T+1 downloads of the full
TOPS/DEEP feeds as **pcap files** captured at dissemination, encoded in
IEX-TP (IEX Cloud, the old free API, shut down 2024-08-31). A recorded feed
is a deterministic latency experiment: replaying HIST pcaps through the
identical collector code measures our own stack's layer-by-layer attribution
(NIC → kernel → app → parse) with perfect repeatability — and gives the
project binary framing/sequence numbers/UDP multicast semantics to contrast
with crypto's JSON-over-WebSocket world.
