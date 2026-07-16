"""Two clock domains, one honesty invariant.

Every record in the platform carries evidence from *both* clock domains:

* the exchange's clock (event time ``E``, transaction time ``T``), and
* our clock (local receive timestamp), plus the **measured error bound** of
  our clock at collection time.

The platform never reports a bare "one-way latency". It reports exactly
three modalities (see ``docs/measurement_validity.md``):

``EXCHANGE_INTERNAL``
    ``E - T`` within a single message, both taken on the exchange's clock.
    Immune to our clock error and to WAN path effects by construction.

``CROSS_CLOCK_APPARENT``
    ``local_recv_ns - E``. Contains network transit *plus* an unknown but
    bounded clock offset. Valid for cross-venue comparisons from a single
    vantage point (our offset cancels) and for change detection over time.
    Never valid as an absolute one-way-delay claim unless the clock error
    budget is printed next to it.

``ROUND_TRIP_ANCHORED``
    Same clock at both ends (websocket ping/pong, order ack RTT). A true
    network-path measurement that anchors the apparent modality.

On AWS, the intended discipline is chrony against the ENA PTP hardware
clock, which typically holds the system clock within ~40 us of true time
(and often single-digit microseconds); chrony exposes an auditable error
bound. This module reads that bound when it exists and degrades gracefully
- and *honestly* - everywhere else.
"""

from __future__ import annotations

import json
import logging
import platform
import re
import shutil
import subprocess
import time
from dataclasses import dataclass, asdict
from enum import Enum

log = logging.getLogger(__name__)


class Modality(str, Enum):
    """The only three latency claims this platform is allowed to make."""

    EXCHANGE_INTERNAL = "exchange_internal"
    CROSS_CLOCK_APPARENT = "cross_clock_apparent"
    ROUND_TRIP_ANCHORED = "round_trip_anchored"


@dataclass(frozen=True)
class ClockErrorBudget:
    """The stated uncertainty of the local clock at collection time.

    ``bound_ns`` is a bound on |local_clock - true_time|. It is not a
    confidence interval and not a guess: on a PTP-disciplined host it comes
    from chrony's reported root dispersion / PHC error bound; anywhere else
    it is a deliberately conservative floor so that downstream tables can
    never silently pretend to more precision than the host has.
    """

    bound_ns: int
    source: str  # "chrony", "chronyc-tracking", "fallback-unverified", ...
    host: str
    detail: str = ""

    def to_json(self) -> str:
        return json.dumps(asdict(self), sort_keys=True)


# A machine with no verified discipline gets a conservative floor. NTP over
# the public internet is typically only good to ~1-5 ms with long tails, so
# an unsynchronised laptop must not claim better than this.
FALLBACK_BOUND_NS = 5_000_000  # 5 ms


def _parse_chronyc_tracking(text: str) -> int | None:
    """Extract a worst-case offset bound from `chronyc tracking` output.

    Uses "Last offset" + "Root dispersion" + "Root delay"/2, the standard
    conservative NTP error budget. Returns nanoseconds, or None if the
    output cannot be parsed.
    """
    fields: dict[str, float] = {}
    for key in ("Last offset", "Root dispersion", "Root delay"):
        m = re.search(rf"^{key}\s*:\s*([-\d.eE]+)\s*seconds", text, re.M)
        if not m:
            return None
        fields[key] = float(m.group(1))
    bound_s = (
        abs(fields["Last offset"])
        + fields["Root dispersion"]
        + fields["Root delay"] / 2.0
    )
    return int(bound_s * 1e9)


def read_clock_error_budget(host: str | None = None) -> ClockErrorBudget:
    """Measure the local clock's error bound, or say honestly that we can't.

    Order of attempts:
      1. ``chronyc tracking`` (Linux collectors running chrony against the
         ENA PHC or another refclock).
      2. Fallback: an explicit, conservative 5 ms floor tagged
         ``fallback-unverified`` so every downstream artifact is labelled.
    """
    host = host or platform.node() or "unknown-host"

    chronyc = shutil.which("chronyc")
    if chronyc:
        try:
            out = subprocess.run(
                [chronyc, "tracking"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if out.returncode == 0:
                bound = _parse_chronyc_tracking(out.stdout)
                if bound is not None:
                    return ClockErrorBudget(
                        bound_ns=bound,
                        source="chronyc-tracking",
                        host=host,
                        detail="last_offset + root_dispersion + root_delay/2",
                    )
        except (subprocess.SubprocessError, OSError) as exc:  # pragma: no cover
            log.warning("chronyc tracking failed: %s", exc)

    return ClockErrorBudget(
        bound_ns=FALLBACK_BOUND_NS,
        source="fallback-unverified",
        host=host,
        detail=(
            "no chrony discipline detected; assuming conservative 5 ms floor "
            "(internet NTP class). Deploy on AWS with chrony + ENA PHC for a "
            "measured sub-40 us bound."
        ),
    )


def now_ns() -> int:
    """Local receive timestamp (nanoseconds, CLOCK_REALTIME)."""
    return time.time_ns()


def monotonic_ns() -> int:
    """Monotonic clock for same-machine deltas (parse timing, RTT anchors)."""
    return time.monotonic_ns()
