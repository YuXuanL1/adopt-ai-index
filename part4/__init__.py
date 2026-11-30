"""Part 4 as a package, so the agent can `from part4 import score_firm`.

score_firm(firm_id, labels_csv_path) is the agent's score_firm tool (Person D). It scores the firm
per fiscal year with the PRIMARY client-informed index (Person C's Part 3 spec, 0-100) and returns
the peer-relative z-score index alongside it. The full official run is src/p4_from_agent.py.
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

_SRC = Path(__file__).resolve().parent / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))


def _r(x, n=1):
    try:
        return None if x != x else round(float(x), n)
    except (TypeError, ValueError):
        return None


def score_firm(firm_id: str, labels_csv_path: str | None = None, guardrails: str = "on") -> dict:
    """Client-informed index (0-100) per fiscal year for one firm, with its five metric scores,
    coverage status, quality flags, the peer-relative z-score alternative, and top verified evidence."""
    import pandas as pd
    from p4_client_index import METHOD, build_client_index, load_investments
    from p4_common import load_config
    from p4_from_agent import CONFIG_10K, firms_frame, mentions_vs_use, prepare
    from p4_index import build

    root = Path(__file__).resolve().parent.parent
    cfg = load_config(CONFIG_10K)
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        p, d, m, ev, names = prepare(root, cfg, guardrails, labels_csv_path)
        firms = firms_frame(root, d)
        ci = build_client_index(p, d, firms, cfg, load_investments(root, cfg))
        res = build(m, firms, cfg)  # peer-relative alternative, in memory
    notes = sorted({str(w.message)[:160] for w in caught})
    cx = ci["index"]
    if firm_id not in set(cx.firm_id):
        return {"firm_id": firm_id, "error": f"no 10-Ks for {firm_id} in the manifest", "notes": notes}
    z = mentions_vs_use(res).set_index(["firm_id", "fiscal_year"])

    years = {}
    for r in cx[cx.firm_id == firm_id].itertuples():
        zr = z.loc[(firm_id, r.fiscal_year)] if (firm_id, r.fiscal_year) in z.index else None
        years[str(r.fiscal_year)] = {
            "client_informed_index": _r(r.client_informed_index), "equal_weight_index": _r(r.equal_weight_index),
            "status": r.source_coverage_status, "headline_eligible": bool(r.headline_eligible),
            "scores_0_100": {"deployment": _r(r.deployment_score), "specificity": _r(r.specificity_score_normalized),
                             "breadth": _r(r.breadth_score), "investment": _r(r.investment_score),
                             "mention_density": _r(r.mention_density_score)},
            "mention_score_all_ai_sentences": _r(r.mention_score_all_ai),
            "evidence_count": int(r.evidence_count), "all_ai_sentences": int(r.all_ai_sentences),
            "consistency": _r(r.consistency_score), "weights_used": r.weights_used,
            "peer_relative_z_index": _r(zr["use_weighted_index"]) if zr is not None else None,
            "quality_flag": r.quality_flag}
    latest = int(cx[cx.firm_id == firm_id].fiscal_year.max())
    evl = ci["evidence"]
    top = evl[(evl.firm_id == firm_id) & (evl.quarter == f"FY{latest}")]
    top = top.sort_values(["deployment_stage", "specificity_score"], ascending=[True, False]).head(3)
    lab_text = Path(labels_csv_path).read_text(errors="ignore") if labels_csv_path and Path(labels_csv_path).exists() else ""
    stand_in = "UNCATEGORIZED" in lab_text or "stand-in" in lab_text or "MOCK-LLM" in lab_text
    return {"firm_id": firm_id, "firm_name": names.get(firm_id),
            "method": METHOD + "; 10-K per fiscal year",
            "by_fiscal_year": years,
            "peer_average_client_index": {row.quarter: _r(row.peer_mean_client_index) for row in
                                          ci["peers"].groupby("quarter", as_index=False).peer_mean_client_index.mean().itertuples()},
            "top_evidence_latest_year": [{"evidence_id": e.evidence_id, "category": e.category_id,
                                          "stage": e.deployment_stage, "specificity": _r(e.specificity_score, 0),
                                          "quote": str(e.evidence_text)[:300]} for e in top.itertuples()],
            "notes": notes + (["labels come from the STAND-IN classifier: do not report as results"] if stand_in else [])}
