# Measurement validity

The platform's founding constraint: **a latency number is only as good as the
clock(s) behind it**, and any subtraction across two clocks inherits the
offset between them. This document is the long version of the README's first
section — the section most comparable repos lack.

## The error floor problem

Typical achieved clock offset by synchronization method:

| Method | Typical offset | Notes |
|---|---|---|
| NTP over the public internet | ~1–5 ms, long tails | path asymmetry is the floor |
| NTP on a LAN, GPS-disciplined source | ~50 µs | |
| chrony + ENA PTP hardware clock (AWS) | typically <40 µs, often single-digit µs | auditable bound via `chronyc tracking` |
| PTP hardware timestamping (colo NICs) | sub-µs | the colocation industry target |

The phenomena under study — exchange-internal queueing, kernel delivery cost,
burst-induced tails — live at µs to low-ms scale. An NTP-disciplined laptop is
therefore *uncalibrated* for cross-clock claims, and this platform treats it
that way: `src/latintel/clocks.py` stamps a conservative 5 ms bound, tagged
`fallback-unverified`, on every record from such a host.

## The two escape hatches

**1. Same-clock exchange fields (Modality 1).** Binance USDⓈ-M futures stamps
`E` (event time) and `T` (transaction time) on the exchange's own clock.
`E − T` is an exchange-internal handling delay with *zero* dependence on the
collector's clock — the highest-value measurement available to an outside
observer, because it needs no synchronization at all. Caveats stated wherever
reported: JSON streams carry these fields at ms granularity (Binance's SBE
streams carry µs — Track B), and E/T semantics differ per venue
(see `docs/exchange_notes.md`).

**2. Discipline + publish (Modality 2).** Where cross-clock deltas are
unavoidable (`local_recv − E`), the collector runs on AWS with chrony
disciplined by the ENA PTP hardware clock and reads the error bound from
`chronyc tracking` (last offset + root dispersion + root delay/2). The bound
is stored **per record** (`clock_error_bound_ns`) and travels into every
derived table and chart subtitle. Apparent latency is legitimate for
comparisons from one vantage point (our offset cancels) and for change
detection — never as an absolute one-way-delay claim.

**Round-trip anchoring (Modality 3).** Websocket ping/pong and paper-account
order-ack RTTs are same-clock at both ends and anchor Modality 2, detecting
path changes (re-routing, congestion) before they are misattributed to the
exchange. RTT ≠ one-way under asymmetry; we never halve it.

## Timestamping as a capability matrix, not a flag

Hardware RX timestamps require a NIC with a PTP hardware clock and driver
support — verified with `ethtool -T <iface>`, never assumed. The tiers:

| Tier | Mechanism | Precision | Where |
|---|---|---|---|
| 1 | `SOF_TIMESTAMPING_RAW_HARDWARE` | sub-µs | NICs with PHC (Intel i210/i40e/ice, mlx4/mlx5; AWS ENA on supported families) |
| 2 | `SO_TIMESTAMPING` / `SO_TIMESTAMPNS` (kernel SW) | ~µs-class | everywhere; still decomposes kernel-delivery vs application latency |
| 3 | AF_PACKET L2 capture | cross-check | independent view of frame arrival |

Even perfect timestamping cannot fix a shared cloud hypervisor: steal time
contaminates the "application queue" layer. Hence distributions with error
budgets, never point latencies — and the pcap-replay control, which at least
makes the *input* deterministic.

## What "kernel bypass" does and doesn't mean here

True kernel bypass (DPDK, ef_vi, OpenOnload/TCPDirect, VMA) removes the
kernel from the data path: ~100–500 ns delivery vs ~1–5 µs for a tuned
kernel path, with far tighter tails (Cloudflare's 10GbE lab measured
~4.3–5 µs kernel delivery to a busy-polling app vs 0.47 µs with OpenOnload).
**io_uring is not kernel bypass** — it amortizes syscalls through shared ring
buffers but packets still traverse the kernel stack; its advantages are
throughput and loss-under-load, not latency. This platform's kernel
experiments (Track B) are therefore framed as *syscall- and wakeup-overhead*
studies (blocking vs `SO_BUSY_POLL` vs pinned affinity), benchmarked against
published reference points — not as bypass.

## The honesty invariant, structurally

- Every record: both clock domains + per-record error bound (`schemas.py`).
- Derived table computes only the three legal modalities (`store.py`).
- Modality-2 charts carry the bound in their subtitles; simulated data is
  watermarked (`dashboard/app.py`, `scripts/make_figures.py`).
- Pre-registration is frozen before outcomes are touched; the stopping rule
  refuses confirmatory reads on partial samples (`experiments/harness.py`).
