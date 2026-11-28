"""Part 4, step 1: passages (+ labels + document manifest) -> firm x quarter metrics.

This is the bridge between Part 2/3 output and the index. It only aggregates; it does not
label anything. Label-based metrics are computed from whatever label columns exist and are
left blank (NaN) when they don't, so the index can be built before Part 3 is finished.

Inputs
  passages   outputs/part2/ai_passages.csv (one row per AI passage)
  labels     optional CSV keyed by passage_id with any of:
             category (C00-C12), specificity (1-5), framing (deployed/planned/...), tone (-1..1 or pos/neg/neu)
  documents  optional manifest of EVERY downloaded document, including ones with no AI hits:
             firm_id, form, filing_date, n_chars, and accession+file (or doc_id); optional period_quarter.
             Without it, document lengths are estimated from the passages and documents with
             zero AI hits are invisible (density is biased upward) - the output is flagged.

Usage
  python src/p4_metrics.py --passages ../outputs/part2/ai_passages.csv \
      [--labels data/passage_labels.csv] [--documents data/documents.csv] --out out/firm_quarter_metrics.csv
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from p4_common import (form_key, is_quarter, last_complete_quarter, load_config, qi, qs,  # noqa: E402
                       quarter_of, write_csv)

LABEL_COLS = ["category", "specificity", "framing", "tone", "quote_verified", "investment_stage", "sentiment", "use_case_id"]
FRAMINGS = {"talk", "plan", "use"}
TONE_MAP = {"positive": 1.0, "pos": 1.0, "opportunity": 1.0, "negative": -1.0, "neg": -1.0,
            "risk": -1.0, "cautious": -1.0, "neutral": 0.0, "neu": 0.0}


# ---------------------------------------------------------------- loading
def _doc_key(df: pd.DataFrame) -> pd.Series:
    if "doc_id" in df.columns and df["doc_id"].notna().all():
        return df["doc_id"].astype(str)
    acc = df["accession"].fillna("").astype(str) if "accession" in df.columns else ""
    fil = df["file"].fillna("").astype(str) if "file" in df.columns else ""
    return df["firm_id"].astype(str) + "|" + acc + "|" + fil


def load_passages(path, labels_path=None) -> pd.DataFrame:
    p = pd.read_csv(path) if not isinstance(path, pd.DataFrame) else path.copy()
    need = {"passage_id", "firm_id", "form", "filing_date"}
    missing = need - set(p.columns)
    if missing:
        raise SystemExit(f"passages file is missing columns: {sorted(missing)}")
    p["form_key"] = p["form"].map(form_key)
    p["doc_key"] = _doc_key(p)
    if "dup_of" not in p.columns:
        p["dup_of"] = np.nan

    if labels_path is not None:
        lab = pd.read_csv(labels_path) if not isinstance(labels_path, pd.DataFrame) else labels_path.copy()
        if "passage_id" not in lab.columns:
            raise SystemExit("labels file needs a passage_id column")
        keep = ["passage_id"] + [c for c in LABEL_COLS if c in lab.columns]
        lab = lab[keep].drop_duplicates("passage_id", keep="last")
        p = p.drop(columns=[c for c in keep[1:] if c in p.columns]).merge(lab, on="passage_id", how="left")
        unknown = set(lab.passage_id) - set(p.passage_id)
        if unknown:
            warnings.warn(f"{len(unknown)} labelled passage_ids are not in the passages file (ignored)")
    for c in LABEL_COLS:
        if c not in p.columns:
            p[c] = np.nan

    # Duplicates are coded once (taxonomy rule): a reprint inherits its original's labels.
    by_id = p.set_index("passage_id")
    for c in LABEL_COLS:
        inherit = p[c].isna() & p["dup_of"].notna()
        p.loc[inherit, c] = p.loc[inherit, "dup_of"].map(by_id[c])

    p["category"] = p["category"].astype("string").str.strip().str.upper()
    p.loc[~p["category"].str.fullmatch(r"C\d\d", na=False), "category"] = pd.NA   # e.g. stand-in "UNCATEGORIZED"
    p["specificity"] = pd.to_numeric(p["specificity"], errors="coerce")
    p["framing"] = p["framing"].astype("string").str.strip().str.lower()
    # A label whose evidence quote failed verification is not trusted: drop the label, keep the passage.
    qv = p["quote_verified"].astype("string").str.strip().str.lower()
    bad = qv.isin(["false", "0", "no"])
    if bad.any():
        p.loc[bad, ["category", "specificity", "framing", "tone", "investment_stage", "sentiment"]] = pd.NA
    p["label_dropped_unverified"] = bad
    tone_num = pd.to_numeric(p["tone"], errors="coerce")
    tone_txt = p["tone"].astype("string").str.strip().str.lower().map(TONE_MAP)
    p["tone"] = tone_num.fillna(tone_txt)
    return p


def load_documents(path, passages: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Return one row per document with n_chars, and where the lengths came from."""
    if path:
        d = pd.read_csv(path)
        need = {"firm_id", "form", "filing_date", "n_chars"}
        missing = need - set(d.columns)
        if missing:
            raise SystemExit(f"documents manifest is missing columns: {sorted(missing)}")
        d["form_key"] = d["form"].map(form_key)
        d["doc_key"] = _doc_key(d)
        # passages from documents not in the manifest -> add them (estimated) and warn
        extra = set(passages.doc_key) - set(d.doc_key)
        if extra:
            warnings.warn(f"{len(extra)} documents have passages but are not in the manifest; lengths estimated")
            est = _estimate_docs(passages[passages.doc_key.isin(extra)])
            d = pd.concat([d, est], ignore_index=True)
        return d, "manifest"
    warnings.warn("No document manifest: lengths are estimated from passage positions and documents "
                  "with zero AI hits are missing, so density is biased upward. Ask Part 1 for the manifest.")
    return _estimate_docs(passages), "estimated_from_passages"


def _estimate_docs(p: pd.DataFrame) -> pd.DataFrame:
    """Document length ~ char_start / (position_pct/100). Works for the Part 2 extractor's columns."""
    q = p.copy()
    ok = q["position_pct"].fillna(0) > 0.5 if "position_pct" in q.columns else pd.Series(False, index=q.index)
    q["est"] = np.where(ok, q.get("char_start", np.nan) / (q.get("position_pct", np.nan) / 100.0), np.nan)
    agg = {"firm_id": "first", "form": "first", "form_key": "first", "filing_date": "first", "est": "median"}
    for c in ["quarter", "fiscal_year"]:
        if c in q.columns:
            agg[c] = "first"
    d = q.groupby("doc_key").agg(agg).reset_index().rename(columns={"est": "n_chars"})
    if d["n_chars"].isna().any():
        warnings.warn("some document lengths could not be estimated; density skips those documents")
    return d


# ---------------------------------------------------------------- quarter assignment
def assign_quarters(p: pd.DataFrame, d: pd.DataFrame, basis: str) -> None:
    p["q"] = p["filing_date"].map(quarter_of)
    d["q"] = d["filing_date"].map(quarter_of)
    if basis == "period":
        def per(row):
            qv = row.get("quarter")
            if is_quarter(qv):
                return qv
            if pd.notna(row.get("fiscal_year")):
                return f"{int(row['fiscal_year'])}Q4"
            return quarter_of(row["filing_date"])
        p["q"] = p.apply(per, axis=1)
        if "period_quarter" in d.columns:
            d["q"] = d["period_quarter"].where(d["period_quarter"].map(is_quarter), d["q"])
        else:
            d["q"] = d.apply(per, axis=1)
    p["qi"] = p["q"].map(qi)
    d["qi"] = d["q"].map(qi)


# ---------------------------------------------------------------- metrics
def compute_metrics(p: pd.DataFrame, d: pd.DataFrame, cfg: dict, last_quarter: str | None = None,
                    start_quarter: str | None = None, length_source: str = "manifest"):
    tcfg, mcfg, cats = cfg["time"], cfg["metrics"], cfg["categories"]
    W = int(tcfg["window_quarters"])
    use_c, talk_c, ctx_c = set(cats["use"]), set(cats["talk"]), set(cats["context"])
    own_c = use_c | talk_c
    count_col = mcfg.get("density_count", "n_strong")
    if count_col not in p.columns:
        warnings.warn(f"{count_col} not in passages; counting 1 hit per passage")
        p[count_col] = 1
    per = float(mcfg.get("density_per_chars", 100000))
    deployed = {s.lower() for s in mcfg.get("deployed_values", ["deployed"])}
    spec_scope = use_c if mcfg.get("specificity_scope", "use") == "use" else own_c
    framing_mode = p["framing"].isin(FRAMINGS).any()
    any_labels = framing_mode or p["category"].notna().any()
    zero_rule = bool(mcfg.get("zero_when_no_evidence", False))
    annual = tcfg.get("frequency", "quarterly") == "annual"
    no_lengths = d["n_chars"].isna().all() if "n_chars" in d.columns else True
    if no_lengths:
        warnings.warn("no document lengths available: density = AI-term hits per document instead of per 100k characters")

    lastq = last_quarter if last_quarter and last_quarter != "auto" else None
    lastq_i = qi(lastq) if lastq else qi(last_complete_quarter())
    forms = sorted(set(d["form_key"]))

    rows, evidence, use_sets = [], [], {}
    for firm in sorted(set(d.firm_id) | set(p.firm_id)):   # firms with zero AI passages still get rows
        pd_f, dd_f = p[p.firm_id == firm], d[d.firm_id == firm]
        first_i = qi(start_quarter) if start_quarter else int(min(dd_f.qi.min() if len(dd_f) else 10**9,
                                                                   pd_f.qi.min() if len(pd_f) else 10**9))
        for t in range(first_i + W - 1, lastq_i + 1):
            if annual and t % 4 != 3:      # annual mode: score fiscal years only (window = the year's 10-K)
                continue
            lo = t - W + 1
            pw = pd_f[(pd_f.qi >= lo) & (pd_f.qi <= t)]
            dw = dd_f[(dd_f.qi >= lo) & (dd_f.qi <= t)]
            if annual and dw.empty:        # no 10-K for this fiscal year (e.g. not filed yet): no observation
                continue
            in_win = set(pw.passage_id)
            # de-duplicate WITHIN the window: drop a reprint only if its original is also in the window
            uniq = pw[pw["dup_of"].isna() | ~pw["dup_of"].isin(in_win)]
            not_ctx = ~pw["category"].isin(ctx_c)  # unlabeled passages are kept for density

            r = {"firm_id": firm, "quarter": qs(t), "window_start": qs(lo),
                 "n_docs": dw.doc_key.nunique(), "n_passages": len(pw), "n_unique": len(uniq),
                 "forms_in_window": ";".join(sorted(set(dw.form_key))),
                 "doc_length_source": "per_document (no lengths)" if no_lengths else length_source}
            if annual:
                r["fiscal_year"] = t // 4
            for f in forms:
                n_f = dw.loc[dw.form_key == f, "doc_key"].nunique()
                hits = pw.loc[(pw.form_key == f) & not_ctx, count_col].sum()
                if no_lengths:
                    r[f"density_{f}"] = hits / n_f if n_f else np.nan
                    continue
                chars = dw.loc[(dw.form_key == f), "n_chars"].sum(min_count=1)
                if pd.isna(chars) or chars <= 0:
                    r[f"density_{f}"] = np.nan  # no document of this type in the window -> missing, not zero
                else:
                    r[f"density_{f}"] = hits / chars * per

            is_lab = uniq["framing"].isin(FRAMINGS) if framing_mode else uniq["category"].notna()
            lab = uniq[is_lab]
            r["label_coverage"] = (len(lab) / len(uniq)) if len(uniq) else np.nan
            # zero rule: the filing exists and every AI passage in it is labelled (or there are none),
            # so "no use passages" really means no disclosed use -> 0, not missing
            complete = r["n_docs"] > 0 and len(lab) == len(uniq)
            zero = 0.0 if (zero_rule and complete) else np.nan
            if any_labels and framing_mode:
                own = lab[~lab.category.isin(ctx_c)]
                use = own[own.framing == "use"]
                plan = own[own.framing == "plan"]
                cats_known = use.category.dropna()
                sset = frozenset(c for c in cats_known if c in use_c)
                use_sets[(firm, t)] = sset
                r["use_breadth"] = (len(sset) if (len(sset) or len(cats_known) == len(use)) else np.nan) \
                    if len(use) else (zero if not np.isnan(zero) else np.nan)
                r["use_share"] = len(use) / len(own) if len(own) else zero
                r["deployed_share"] = len(use) / (len(use) + len(plan)) if (len(use) + len(plan)) else zero
                sp = use["specificity"].dropna()
                r["specificity"] = sp.mean() if len(sp) else zero
                tn = own["tone"].dropna()
                r["tone"] = tn.mean() if len(tn) else np.nan
                r["n_use"], r["n_plan"], r["n_talk"] = len(use), len(plan), int((own.framing == "talk").sum())
                r["n_context"] = int(lab.category.isin(ctx_c).sum())
                r["n_unverified_dropped"] = int(pw["label_dropped_unverified"].sum())
            elif any_labels:
                own = lab[lab.category.isin(own_c)]
                use = lab[lab.category.isin(use_c)]
                sset = frozenset(use.category)
                use_sets[(firm, t)] = sset
                r["use_breadth"] = len(sset)
                r["use_share"] = len(use) / len(own) if len(own) else np.nan
                sp = lab.loc[lab.category.isin(spec_scope), "specificity"].dropna()
                r["specificity"] = sp.mean() if len(sp) else np.nan
                fr = use["framing"].dropna()
                r["deployed_share"] = fr.isin(deployed).mean() if len(fr) else np.nan
                tn = own["tone"].dropna()
                r["tone"] = tn.mean() if len(tn) else np.nan
                r["n_use"], r["n_talk"] = len(use), int(lab.category.isin(talk_c).sum())
                r["n_context"] = int(lab.category.isin(ctx_c).sum())
            rows.append(r)
            ev = pw[["passage_id", "form", "filing_date", "category", "dup_of"]].copy()
            ev.insert(0, "quarter", qs(t))
            ev.insert(0, "firm_id", firm)
            ev["counted_as_unique"] = ev.passage_id.isin(set(uniq.passage_id))
            evidence.append(ev)

    m = pd.DataFrame(rows)
    if any_labels and len(m):
        # persistence: share of LAST YEAR's use categories (window t-4) still named in window t
        def persist(row):
            prev = use_sets.get((row.firm_id, qi(row.quarter) - 4))
            cur = use_sets.get((row.firm_id, qi(row.quarter)), frozenset())
            return len(cur & prev) / len(prev) if prev else np.nan
        m["persistence"] = m.apply(persist, axis=1)
    else:
        for c in ["use_breadth", "use_share", "specificity", "deployed_share", "tone", "persistence"]:
            m[c] = np.nan
    ev = pd.concat(evidence, ignore_index=True) if evidence else pd.DataFrame()
    return m, ev


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--passages", required=True)
    ap.add_argument("--labels")
    ap.add_argument("--documents")
    ap.add_argument("--config")
    ap.add_argument("--last-quarter", help="e.g. 2026Q3 (default: config, auto = last complete quarter)")
    ap.add_argument("--start-quarter", help="first quarter of the backfill (default: first document)")
    ap.add_argument("--out", default="out/firm_quarter_metrics.csv")
    ap.add_argument("--evidence-out", default=None)
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    p = load_passages(a.passages, a.labels)
    d, src = load_documents(a.documents, p)
    assign_quarters(p, d, cfg["time"]["date_basis"])
    m, ev = compute_metrics(p, d, cfg, a.last_quarter or cfg["time"].get("last_quarter"),
                            a.start_quarter, src)
    out = Path(a.out)
    write_csv(m, out)
    write_csv(ev, Path(a.evidence_out) if a.evidence_out else out.with_name("evidence_map.csv"))
    print(f"wrote {out} ({len(m)} firm-quarters, {m.firm_id.nunique() if len(m) else 0} firms); "
          f"label coverage {p['category'].notna().mean():.0%}; lengths: {src}")


if __name__ == "__main__":
    main()
