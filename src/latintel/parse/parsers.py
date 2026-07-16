"""Parser variants under test (EXP-001).

Three JSON decode paths for Binance futures combined-stream frames, each
returning the same normalized tuple ``(stream, symbol, E, T)``:

* ``stdlib``  — ``json.loads`` (baseline, pure-Python C accelerator),
* ``orjson``  — Rust SIMD parser,
* ``msgspec`` — msgspec with a pre-built ``Struct`` decoder (schema-aided,
  the strongest a-priori variant).

Binance's SBE market-data streams (microsecond timestamps vs JSON's
milliseconds) are a Track-B item: the schema-published SBE decode path is
registered in the roadmap and deliberately not stubbed here — the
experiment report states that scope boundary rather than faking it.
"""

from __future__ import annotations

import json
from typing import Callable

import msgspec
import orjson

ParsedFrame = tuple[str, str, int, int | None]


class _Combined(msgspec.Struct):
    stream: str
    data: dict


def _parse_stdlib(payload: bytes) -> ParsedFrame:
    msg = json.loads(payload)
    d = msg.get("data", msg)
    stream = msg.get("stream", d.get("e", "")).split("@")[1].split(".")[0] if "stream" in msg else d.get("e", "")
    return stream, d.get("s", "?"), int(d["E"]), (int(d["T"]) if "T" in d else None)


def _parse_orjson(payload: bytes) -> ParsedFrame:
    msg = orjson.loads(payload)
    d = msg.get("data", msg)
    stream = msg.get("stream", d.get("e", "")).split("@")[1].split(".")[0] if "stream" in msg else d.get("e", "")
    return stream, d.get("s", "?"), int(d["E"]), (int(d["T"]) if "T" in d else None)


_combined_decoder = msgspec.json.Decoder(_Combined)


def _parse_msgspec(payload: bytes) -> ParsedFrame:
    msg = _combined_decoder.decode(payload)
    d = msg.data
    stream = msg.stream.split("@")[1].split(".")[0]
    return stream, d.get("s", "?"), int(d["E"]), (int(d["T"]) if "T" in d else None)


PARSERS: dict[str, Callable[[bytes], ParsedFrame]] = {
    "stdlib": _parse_stdlib,
    "orjson": _parse_orjson,
    "msgspec": _parse_msgspec,
}
