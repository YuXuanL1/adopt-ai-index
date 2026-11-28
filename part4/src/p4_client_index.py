"""PRIMARY INDEX: Part 3's final component rules (src/part3_calculate_metrics.py) + Part 4 weights.

Five core metrics on a fixed 0-100 scale, per firm x fiscal year (annual 10-K; never turned into
quarterly points). Qualifying evidence = verified label, framing plan/use, category C01-C10
(C11 strategy, C12 risk and C00 never count). One use case = one passage unless the labels carry
a use_case_id.
  D mention density   100 x min(1, (1000 x qualifying sentences / total sentences) / 10)
  B breadth           100 x distinct qualifying categories / 10
  S specificity       25 x (mean use-case specificity - 1)
  A deployment        100 x share of use cases labelled "use" (plan = 0)
  I investment        separately verified annotation: none 0, announced 50, documented 100
Client-informed index = .30A + .25S + .20B + .15I + .10D ; equal-weight index = mean of the five.
While investment is unverified its 15% is re-spread over the other four (flagged).

Missing-data policy:
  10-K missing                         -> no index (NaN), status "missing"
  some passages unlabelled/unverified  -> computed but status "provisional", not in headline comparisons
  complete, zero qualifying evidence   -> 0, flagged "zero disclosed evidence - not verified absence of AI"
  a core metric cannot be computed     -> NaN (except investment under reweight, flagged)
Supplementary (outside the index): consistency, sentiment.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd

CORE = ["mention_density_score", "breadth_score", "specificity_score_normalized", "deployment_score", "investment_score"]


# ---------------------------------------------------------------- the spec's reference calculation
def calculate_index(row: dict | pd.Series, weights: dict[str, float]) -> dict:
    """Spec section 9, extended with the investment re-weighting stand-in.

    Returns client_informed_index, equal_weight_index and the weights actually used."""
    if abs(sum(weights.values()) - 1.0) > 1e-9:
        raise ValueError("weights must sum to 1.00")
    if row.get("source_coverage_status") == "missing":
        return {"client_informed_index": np.nan, "equal_weight_index": np.nan, "weights_used": ""}
    if row.get("evidence_count", 0) == 0 and row.get("source_coverage_status") == "complete":
        return {"client_informed_index": 0.0, "equal_weight_index": 0.0, "weights_used": "zero-evidence"}
    vals = {k: row.get(k, np.nan) for k in weights}
    for k, v in vals.items():
        if pd.notna(v) and not (0 <= v <= 100):
            raise ValueError(f"{k}={v} outside 0-100")
    use = {k: w for k, w in weights.items() if pd.notna(vals[k])}
    missing = set(weights) - set(use)
    if missing - {"investment_score"} or (missing and not row.get("_reweight_investment", False)):
        return {"client_informed_index": np.nan, "equal_weight_index": np.nan,
                "weights_used": "incomplete: " + ",".join(sorted(missing))}
    tot = sum(use.values())
    client = sum(vals[k] * w / tot for k, w in use.items())
    equal = sum(vals[k] for k in use) / len(use)
    wtxt = "spec" if not missing else "reweighted:" + ",".join(f"{k.split('_')[0]}={w / tot:.3f}" for k, w in use.items())
    return {"client_informed_index": round(client, 2), "equal_weight_index": round(equal, 2), "weights_used": wtxt}


# ---------------------------------------------------------------- metrics from labelled evidence
def _stage(framing, cc):
    return cc["framing_to_stage"].get(str(framing).lower()) if pd.notna(framing) else None


def _year(period) -> int | None:
    m = re.search(r"(\d{4})", str(period))
    return int(m.group(1)) if m else None


def load_investments(root, cfg: dict) -> pd.DataFrame | None:
    """C's optional outputs/part3/investment_annotations.csv (firm_id, period, investment_stage, evidence_id)."""
    from pathlib import Path
    rel = cfg["client_index"].get("investment_annotations")
    f = Path(root) / rel if rel else None
    return pd.read_csv(f) if f is not None and f.exists() else None


METHOD = ("Client-informed index: .30 deployment + .25 specificity + .20 breadth + .15 investment + "
          ".10 mention density, each 0-100; components follow Part 3's final rules "
          "(C01-C10 business-use evidence, plan/use, breadth /10, deployment = share 'use')")


def investment_lookup(inv: pd.DataFrame | None, values: dict) -> dict:
    """C's investment_annotations.csv -> {(firm_id, fiscal_year): (stage, score or None, flag)}.
    announced/documented need an evidence_id; unknown or invalid stays missing (never 0)."""
    out = {}
    if inv is None or not len(inv):
        return out
    for r in inv.to_dict("records"):
        fy = _year(r.get("period"))
        if fy is None:
            continue
        stage = str(r.get("investment_stage") or "unknown").strip().lower()
        ev = str(r.get("evidence_id") or "").strip()
        ev = "" if ev.lower() == "nan" else ev
        if stage not in values:
            out[(str(r["firm_id"]), fy)] = (stage, None, "invalid investment_stage")
        elif stage in ("announced", "documented") and not ev:
            out[(str(r["firm_id"]), fy)] = (stage, None, "investment evidence_id missing")
        else:
            out[(str(r["firm_id"]), fy)] = (stage, values[stage], "")
    return out


def build_client_index(p: pd.DataFrame, d: pd.DataFrame, firms: pd.DataFrame, cfg: dict,
                       investments: pd.DataFrame | None = None) -> dict[str, pd.DataFrame]:
    """p: passages with labels (after p4_metrics.load_passages); d: one row per 10-K with fiscal_year,
    n_sentences, status; firms: firm_id, sectors; investments: optional C-format annotations."""
    cc = cfg["client_index"]
    W = cc["weights"]
    stage_v = cc["stage_values"]
    inv_v = {k.lower(): v for k, v in cc["investment_values"].items()}
    elig_fr = set(cc["eligible_framings"])
    if "eligible_categories" in cc:
        elig_cat = set(cc["eligible_categories"])
        is_cat = lambda c: c.isin(elig_cat)
    else:                                               # older configs: everything but the exclusions
        excl = set(cc.get("excluded_categories", []))
        is_cat = lambda c: ~c.isin(excl)
    reweight = cc.get("missing_investment", "reweight") == "reweight"
    inv_lut = investment_lookup(investments, inv_v)
    has_sent = "sentiment" in p.columns and p["sentiment"].notna().any()
    tags = firms.set_index("firm_id")["sectors"].to_dict() if firms is not None else {}

    p = p.copy()
    p["_labelled"] = p["framing"].notna()
    p["eligible_adoption"] = p["_labelled"] & p["framing"].isin(elig_fr) & is_cat(p["category"])
    p["deployment_stage"] = [(_stage(f, cc) or "unknown").capitalize() for f in p["framing"]]
    if cc.get("use_case_key", "passage") == "category":
        uc_id = p.firm_id + "_FY" + p.fiscal_year.astype(str) + "_" + p["category"].fillna("UNCAT").astype(str)
    else:                                           # C's rule: the label's use_case_id, else the passage
        given = p["use_case_id"].fillna("").astype(str).str.strip() if "use_case_id" in p.columns else pd.Series("", index=p.index)
        given = given.where(~given.isin(["", "nan", "None"]), "")
        uc_id = given.where(given != "", p["passage_id"].astype(str))
    p["use_case_id"] = np.where(p.eligible_adoption, uc_id.fillna("").astype(str), "")

    rows, cats_by = [], {}
    for doc in d.sort_values(["firm_id", "fiscal_year"]).itertuples():
        pw = p[(p.firm_id == doc.firm_id) & (p.fiscal_year == doc.fiscal_year)]
        flags = []
        n_unlab = int((~pw._labelled).sum())
        n_dropped = int(pw.get("label_dropped_unverified", pd.Series(False, index=pw.index)).sum())
        bad_status = str(getattr(doc, "status", "ok")).lower() in ("missing", "failed", "error", "not_found", "skipped")
        ok_doc = not bad_status and pd.notna(doc.n_sentences) and doc.n_sentences > 0
        status = "missing" if not ok_doc else ("provisional" if n_unlab else "complete")
        if n_unlab:
            flags.append(f"{n_unlab} passages unlabelled or unverified ({n_dropped} failed quote check)")
        ev = pw[pw.eligible_adoption]
        r = {"firm_id": doc.firm_id, "sector": tags.get(doc.firm_id, ""), "quarter": f"FY{doc.fiscal_year}",
             "fiscal_year": int(doc.fiscal_year), "source_coverage_status": status,
             "taxonomy_version": cc["taxonomy_version"], "metric_version": cc["metric_version"],
             "evidence_count": int(len(ev)), "all_ai_sentences": int(len(pw)), "total_sentences": doc.n_sentences}
        div = cc["density_divisor_per_1000_sentences"]
        dens = lambda n: 100 * min(1.0, (1000 * n / doc.n_sentences) / div) if ok_doc and doc.n_sentences else np.nan
        r["mention_score_all_ai"] = round(dens(len(pw)), 2) if ok_doc else np.nan   # label-free "mentions"
        r["mention_density_score"] = round(dens(len(ev)), 2) if ok_doc else np.nan

        # use cases: C's rule - group by use_case_id; a use case is "use" if any passage says so,
        # its specificity is the strongest documented detail
        uc = ev.assign(_cat=ev["category"].fillna("UNCAT"))
        cats = sorted(c for c in uc._cat.unique() if c != "UNCAT")
        cats_by[(doc.firm_id, int(doc.fiscal_year))] = set(cats)
        conflict = bool(len(ev)) and (uc.groupby("use_case_id")._cat.nunique() > 1).any()
        if conflict:
            flags.append("conflicting categories for one use_case_id: breadth, specificity, deployment not computable")
        if len(ev) and not conflict:
            per = uc.groupby("use_case_id").agg(spec=("specificity", "max"),
                                                stage=("framing", lambda s: max((stage_v.get(_stage(f, cc), np.nan) for f in s), default=np.nan)))
            r["breadth_score"] = round(100 * min(1.0, len(cats) / cc["breadth_denominator"]), 2)
            sp = per.spec.dropna()
            r["specificity_score_normalized"] = round(25 * (sp.mean() - 1), 2) if len(sp) else np.nan
            if not len(sp):
                flags.append("specificity not rated")
            st = per.stage.dropna()
            r["deployment_score"] = round(100 * st.mean(), 2) if len(st) else np.nan
            r["n_use_cases"] = int(len(per))
        elif conflict:
            for k in ["breadth_score", "specificity_score_normalized", "deployment_score"]:
                r[k] = np.nan
            r["n_use_cases"] = np.nan
        else:
            for k in ["breadth_score", "specificity_score_normalized", "deployment_score"]:
                r[k] = 0.0 if status == "complete" else np.nan
            r["n_use_cases"] = 0
        stage_i, score_i, flag_i = inv_lut.get((doc.firm_id, int(doc.fiscal_year)), ("unknown", None, ""))
        if score_i is not None and stage_i == "none" and status != "complete":
            score_i, flag_i = None, "investment 'none' needs complete coverage"
        r["investment_stage"] = stage_i
        r["investment_score"] = float(score_i) if score_i is not None else np.nan
        if flag_i:
            flags.append(flag_i)
        if np.isnan(r["investment_score"]):
            flags.append("investment not verified" + (": weight re-spread over D,B,S,A" if reweight else ""))
        if len(ev) and cc.get("use_case_key", "passage") == "passage" and \
                ("use_case_id" not in pw.columns or (uc.use_case_id == uc.passage_id).all()):
            flags.append("use cases = passages (no use_case_id): provisional")
        res = calculate_index({**r, "_reweight_investment": reweight}, W)
        r.update(res)
        if r["evidence_count"] == 0 and status == "complete":
            flags.append("zero disclosed evidence - not verified absence of AI")
        if has_sent and len(ev):
            s = ev["sentiment"].astype(str).str.lower()
            r["positive_sentiment_pct"] = round(100 * (s == "positive").mean(), 1)
            r["cautious_sentiment_pct"] = round(100 * (s == "cautious").mean(), 1)
        else:
            r["positive_sentiment_pct"] = r["cautious_sentiment_pct"] = np.nan
        r["headline_eligible"] = status == "complete" and pd.notna(r["client_informed_index"])
        r["quality_flag"] = "; ".join(flags) if flags else "ok"
        rows.append(r)

    out = pd.DataFrame(rows)
    # consistency (supplementary): share of last year's eligible categories still present
    def cons(row):
        prev = cats_by.get((row.firm_id, row.fiscal_year - 1))
        if not prev:
            return np.nan  # unavailable, not zero
        return round(100 * len(cats_by[(row.firm_id, row.fiscal_year)] & prev) / len(prev), 1)
    out["consistency_score"] = out.apply(cons, axis=1)

    # spec section 10: peer min-max alternative with FIXED bounds over the whole panel
    for k in CORE:
        x = out[k]
        lo, hi = x.min(), x.max()
        out[k + "_peer_minmax"] = 0.0 if (pd.isna(lo) or hi - lo < 1e-9) else ((x - lo) / (hi - lo) * 100).round(2)
    mm = [calculate_index({**row, **{k: row[k + "_peer_minmax"] for k in CORE}, "_reweight_investment": reweight}, W)
          for row in out.to_dict("records")]
    out["client_informed_index_peer_minmax"] = [m["client_informed_index"] for m in mm]

    cols = ["firm_id", "sector", "quarter", "fiscal_year", "source_coverage_status", "quality_flag", "headline_eligible",
            "taxonomy_version", "metric_version", *CORE, "client_informed_index", "equal_weight_index", "weights_used",
            "n_use_cases", "investment_stage",
            "consistency_score", "positive_sentiment_pct", "cautious_sentiment_pct", "evidence_count",
            "all_ai_sentences", "total_sentences", "mention_score_all_ai", "client_informed_index_peer_minmax",
            *[k + "_peer_minmax" for k in CORE]]
    out = out[cols]

    lib = p[p.eligible_adoption].copy()
    url = d.set_index("accession")["doc_url"] if "doc_url" in d.columns else pd.Series(dtype=str)
    evidence = pd.DataFrame({
        "evidence_id": lib.passage_id, "firm_id": lib.firm_id, "sector": lib.firm_id.map(tags),
        "quarter": "FY" + lib.fiscal_year.astype(str), "source_id": lib.accession, "source_url": lib.accession.map(url),
        "source_type": lib.get("form", "10-K"), "source_page": lib.get("section"),
        "evidence_text": lib.get("evidence_quote", lib.get("focus_text")), "eligible_adoption": True,
        "category_id": lib.category, "use_case_id": lib.use_case_id, "specificity_score": lib.specificity,
        "deployment_stage": lib.deployment_stage,
        "investment_stage": lib["investment_stage"] if "investment_stage" in lib else None,
        "sentiment": lib["sentiment"] if "sentiment" in lib else None,
        "review_status": np.where(lib.get("quote_verified", True).astype(str).str.lower().isin(["true", "1"]),
                                  "Verified quote", "Pending")})

    cov = pd.DataFrame([{"firm_id": r.firm_id, "quarter": f"FY{r.fiscal_year}", "required_document": "10-K",
                         "accession": r.accession, "retrieval_status": getattr(r, "status", "ok"),
                         "total_sentences": r.n_sentences, "total_characters": r.n_chars,
                         "ai_sentences_extracted": int(((p.firm_id == r.firm_id) & (p.fiscal_year == r.fiscal_year)).sum()),
                         "ai_sentences_labelled": int(((p.firm_id == r.firm_id) & (p.fiscal_year == r.fiscal_year) & p._labelled).sum()),
                         "source_period": f"FY{r.fiscal_year} (10-K filed {r.filing_date})"} for r in d.itertuples()])

    expanded = out.assign(sector=out.sector.fillna("").str.split(";")).explode("sector")
    peers = (expanded[expanded.headline_eligible].groupby(["sector", "quarter"])
             .agg(peer_mean_client_index=("client_informed_index", "mean"),
                  peer_mean_equal_index=("equal_weight_index", "mean"), n_firms=("firm_id", "nunique"))
             .round(2).reset_index())
    return {"index": out, "evidence": evidence, "coverage": cov, "peers": peers, "passages": p}


def compare_rankings(primary: pd.DataFrame, alt: pd.Series, label: str) -> dict:
    """Spearman of firm rankings per fiscal year (ranks then Pearson, no scipy), plus rank shifts."""
    j = primary[["firm_id", "fiscal_year", "client_informed_index"]].assign(alt=alt.values).dropna()
    rs, shifts = [], []
    for _, g in j.groupby("fiscal_year"):
        if len(g) >= 3 and g.client_informed_index.std() > 0 and g.alt.std() > 0:
            a, b = g.client_informed_index.rank(), g.alt.rank()
            rs.append(a.corr(b))
            shifts += list((a - b).abs())
    return {"variant": label, "years_compared": len(rs),
            "mean_spearman": round(float(np.mean(rs)), 3) if rs else np.nan,
            "mean_abs_rank_shift": round(float(np.mean(shifts)), 2) if shifts else np.nan,
            "max_abs_rank_shift": int(max(shifts)) if shifts else np.nan}
