"""Streamlit dashboard — illustrates the research memo; never substitutes for it.

Three audience views, mapped to the teams the platform serves:

* **Algorithm Developers** — the layer attribution view: where does the
  delay accumulate (exchange-internal E-T vs apparent transit)?
* **Traders** — the regime view: when will latency spike (message-rate
  regimes, anomalous buckets)?
* **Business Development** — the venue/experiment view: experiment report
  cards with effect sizes and CIs.

Honesty-by-typography rule (enforced here): Modality-1 charts are titled
"exchange-internal delay" without qualification; every Modality-2 chart
carries the running clock error bound in its subtitle. Anything measured
from the bundled simulation is labelled SIM in the page header.

Run:  streamlit run src/latintel/dashboard/app.py -- --data data/demo
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st


def _data_root() -> Path:
    args = sys.argv[1:]
    if "--data" in args:
        return Path(args[args.index("--data") + 1])
    return Path("data/demo")


@st.cache_data
def load(root: str):
    root_p = Path(root)
    out = {}
    for name in ("et_by_symbol_hour", "regime_quantiles", "anomalous_buckets",
                 "apparent_summary", "bucket_rates"):
        p = root_p / "derived" / f"{name}.parquet"
        out[name] = pd.read_parquet(p) if p.exists() else None
    exp = root_p / "derived" / "EXP-001_result.json"
    out["exp001"] = json.loads(exp.read_text()) if exp.exists() else None
    meta = root_p / "derived" / "dataset_meta.json"
    out["meta"] = json.loads(meta.read_text()) if meta.exists() else {}
    return out


def main() -> None:
    st.set_page_config(page_title="Latency Intelligence Platform", layout="wide")
    data = load(str(_data_root()))
    meta = data["meta"]

    st.title("Latency Intelligence Platform")
    venue = meta.get("venue", "unknown")
    if str(venue).startswith("sim:"):
        st.warning(
            f"SIMULATED DATA — venue={venue}. These charts demonstrate the pipeline "
            "on a synthetic feed with known ground truth; they are not venue measurements.",
            icon="⚠️",
        )
    st.caption(
        f"capture `{meta.get('capture_id', '?')}` · venue `{venue}` · "
        f"region `{meta.get('region', '?')}` · "
        f"clock error bound ±{meta.get('clock_error_bound_ms', '?'):.3f} ms "
        f"({meta.get('clock_source', '?')})"
    )

    tab_algo, tab_trader, tab_bd = st.tabs(
        ["Algorithm Developers", "Traders", "Business Development"]
    )

    with tab_algo:
        st.header("Where does the delay accumulate?")
        st.subheader("Exchange-internal delay (E−T), same-clock — no sync assumptions")
        et = data["et_by_symbol_hour"]
        if et is not None:
            sym = st.selectbox("symbol", sorted(et["symbol"].unique()))
            g = et[et["symbol"] == sym].set_index("hour")
            st.line_chart(g[["p50", "p90", "p99"]])
            st.dataframe(g, use_container_width=True)
        ap = data["apparent_summary"]
        if ap is not None:
            bound = float(ap["clock_error_bound_ms"].max())
            st.subheader(
                "Apparent latency (cross-clock) — "
                f"includes clock offset, bounded at ±{bound:.3f} ms"
            )
            st.caption(
                "Modality 2: valid for comparisons from one vantage and for change "
                "detection; never an absolute one-way-delay claim."
            )
            st.dataframe(ap, use_container_width=True)

    with tab_trader:
        st.header("When will latency spike?")
        rates = data["bucket_rates"]
        if rates is not None:
            st.subheader("Message rate per minute (regime driver)")
            st.line_chart(rates.set_index("bucket")["msg_per_s"])
        rq = data["regime_quantiles"]
        if rq is not None:
            st.subheader("E−T quantiles per regime (block-bootstrap CIs)")
            st.dataframe(rq, use_container_width=True)
        an = data["anomalous_buckets"]
        if an is not None:
            st.subheader("Anomalous minutes (p99 outside baseline bootstrap band)")
            flagged = an[an["anomalous"]]
            st.write(f"{len(flagged)} of {len(an)} buckets flagged — candidates "
                     "pending artifact controls, not findings.")
            st.dataframe(flagged, use_container_width=True)

    with tab_bd:
        st.header("Experiment report card")
        exp = data["exp001"]
        if exp:
            st.subheader(f"{exp['exp_id']} — parser benchmark")
            st.markdown(f"**Verdict:** {exp['verdict']}")
            st.json(exp["metrics"], expanded=False)
            st.json(exp["effects"], expanded=False)
            st.caption(
                f"planned n={exp['planned_n']}, observed n={exp['observed_n']}, "
                f"stopped_early={exp['stopped_early']}"
            )
        else:
            st.info("No experiment results found in this dataset.")


if __name__ == "__main__":
    main()
