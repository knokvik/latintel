"""Collector interface shared by live venues, replay, and simulation.

A collector is anything that yields ``Event``s stamped with both clock
domains. Live websocket collectors, the pcap/jsonl replay harness, and the
synthetic feed all implement the same iterator so that downstream code —
the store, the analysis layer, the experiment harness — cannot tell them
apart. That is what makes replay a *controlled* experiment: identical
collector code, deterministic input.
"""

from __future__ import annotations

from typing import Iterator, Protocol

from ..schemas import CaptureContext, Event


class Collector(Protocol):
    ctx: CaptureContext

    def events(self) -> Iterator[Event]:
        """Yield normalized events until the source is exhausted/stopped."""
        ...
