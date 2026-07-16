"""Pre-registered experiment harness.

Every experiment in this platform follows the same discipline:

1. **Pre-register** — before touching outcome data, write the hypothesis,
   the predicted direction, the minimum effect worth caring about, the
   trial size *derived from a power analysis on measured rates*, and the
   artifact controls (alternative explanations that must be ruled out).
2. **Fixed stopping rule** — the experiment ends when the pre-registered
   sample size completes. No peeking-and-stopping: interim looks silently
   inflate the false-positive rate.
3. **Report effect sizes with block-bootstrap CIs** — never a bare
   p-value; a null result is reported as a null with its confidence
   interval, which is itself a finding about the operating point.

The harness enforces (2) structurally: ``Experiment.run`` receives the
registered plan and executes exactly ``planned_n`` units before any
statistic is computed.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field, asdict
from pathlib import Path


@dataclass(frozen=True)
class PreRegistration:
    """The registered plan. Frozen: written once, before the run."""

    exp_id: str
    title: str
    hypothesis: str
    predicted_direction: str
    min_effect: str            # smallest effect worth acting on, with units
    planned_n: int             # derived from power analysis — see power.py
    power_note: str            # the derivation, in one sentence
    artifact_controls: list[str]
    created_utc: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(asdict(self), indent=2) + "\n")


@dataclass
class ExperimentResult:
    exp_id: str
    planned_n: int
    observed_n: int
    stopped_early: bool          # must be False for a valid confirmatory read
    metrics: dict                # per-arm quantiles with CIs
    effects: dict                # pairwise differences with block-bootstrap CIs
    verdict: str                 # "confirmed" | "null" | "refuted" + one line
    notes: list[str]
    finished_utc: str = field(default_factory=lambda: time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))

    def save(self, path: str | Path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(asdict(self), indent=2) + "\n")


def check_stopping_rule(planned_n: int, observed_n: int) -> None:
    """A confirmatory read is only valid on the full registered sample."""
    if observed_n < planned_n:
        raise RuntimeError(
            f"stopping rule violated: observed {observed_n} < planned {planned_n}. "
            "Peeking-and-stopping converts a 5% false-positive rate into something "
            "far larger; finish the registered sample or label the result exploratory."
        )
