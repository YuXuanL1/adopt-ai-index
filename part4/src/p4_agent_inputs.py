"""Read Person A's agent outputs (10-K scope) into the frames Part 4 expects.

  outputs/part1/tenk_manifest.csv   one row per 10-K      -> documents (with n_chars)
  outputs/agent/ai_passages.csv     one row per AI sentence -> passages
  outputs/agent/agent_labels.csv    one row per passage x guardrails setting -> labels

Document length (density denominator) = length of the 10-K text Person A's own extractor
read, so it is consistent with the passage character offsets:
  0. an n_chars column in tenk_manifest.csv, if Person A adds one, else
  0b. part4/data/tenk_lengths.csv (measured once from the raw filings, then reused), else
  1. data/text/<accession>.txt (cached by fetch_filing), else
  2. the raw HTML at local_path converted with Person A's html_to_text, else
  3. missing -> density falls back to AI sentences per 10-K (flagged).
"""
from __future__ import annotations

import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd


def _html_to_text(root: Path):
    src = root / "src"
    if str(src) not in sys.path:
        sys.path.insert(0, str(src))
    try:
        from text_utils import html_to_text  # Person A's converter
        return html_to_text
    except Exception:
        return None


LENGTHS = Path(__file__).resolve().parents[1] / "data" / "tenk_lengths.csv"
_LEN_CACHE: dict | None = None


def doc_length(root: Path, accession: str, local_path: str | float, conv) -> tuple[float, str]:
    global _LEN_CACHE
    if _LEN_CACHE is None:
        _LEN_CACHE = dict(pd.read_csv(LENGTHS)[["accession", "n_chars"]].values) if LENGTHS.exists() else {}
    if accession in _LEN_CACHE and _LEN_CACHE[accession] > 0:
        return float(_LEN_CACHE[accession]), "lengths_file"
    cached = root / "data" / "text" / f"{accession}.txt"
    if cached.exists():
        return float(len(cached.read_text(encoding="utf-8"))), "text_cache"
    if isinstance(local_path, str) and local_path and (root / local_path).exists() and conv:
        try:
            return float(len(conv((root / local_path).read_bytes()))), "raw_html"
        except Exception:
            pass
    return np.nan, "missing"


def load_agent_outputs(root: str | Path, guardrails: str = "on", labels_csv: str | Path | None = None):
    """Return (passages, labels, documents) as DataFrames ready for p4_metrics."""
    root = Path(root)
    man = pd.read_csv(root / "outputs" / "part1" / "tenk_manifest.csv")
    pas = pd.read_csv(root / "outputs" / "agent" / "ai_passages.csv")
    lab_path = Path(labels_csv) if labels_csv else root / "outputs" / "agent" / "agent_labels.csv"
    lab = pd.read_csv(lab_path) if lab_path.exists() else pd.DataFrame(columns=["passage_id"])

    conv = _html_to_text(root)
    lens = [doc_length(root, a, lp, conv) for a, lp in zip(man.accession, man.get("local_path", [None] * len(man)))]
    if "n_chars" in man.columns:  # Person A can store lengths in the manifest so any laptop gets real density
        lens = [(float(n), "manifest") if pd.notna(n) and n > 0 else l for n, l in zip(man.n_chars, lens)]
    # Cache: lengths measured once are saved in part4/data/tenk_lengths.csv (small, committed), so the
    # agent's score_firm is instant and density works on laptops without the raw filings.
    new = {a: n for a, (n, src) in zip(man.accession, lens) if src in ("raw_html", "text_cache") and n == n}
    if new:
        cached = pd.read_csv(LENGTHS) if LENGTHS.exists() else pd.DataFrame(columns=["accession", "firm_id", "fiscal_year", "n_chars"])
        add = man[man.accession.isin(set(new) - set(cached.accession))][["accession", "firm_id", "fiscal_year"]].copy()
        if len(add):
            add["n_chars"] = add.accession.map(new)
            pd.concat([cached, add], ignore_index=True).to_csv(LENGTHS, index=False)
    docs = pd.DataFrame({
        "firm_id": man.firm_id, "firm_name": man.get("firm_name"), "accession": man.accession,
        "file": man.primary_doc, "form": man.form, "filing_date": man.filing_date,
        "fiscal_year": man.fiscal_year, "period_quarter": man.fiscal_year.astype(int).astype(str) + "Q4",
        "n_chars": [n for n, _ in lens], "length_source": [s for _, s in lens], "doc_url": man.get("doc_url"),
        "status": man.get("status", "ok")})
    sent = pd.read_csv(LENGTHS).set_index("accession")["n_sentences"] if LENGTHS.exists() and \
        "n_sentences" in pd.read_csv(LENGTHS, nrows=1).columns else pd.Series(dtype=float)
    docs["n_sentences"] = docs.accession.map(sent)
    if "n_sentences" in man.columns:
        docs["n_sentences"] = man["n_sentences"].where(man["n_sentences"].notna(), docs["n_sentences"])
    if docs.n_sentences.isna().any():
        warnings.warn(f"{int(docs.n_sentences.isna().sum())} 10-Ks have no sentence count: the client index "
                      "needs it for mention density (add them to part4/data/tenk_lengths.csv)")
    if docs.n_chars.isna().any():
        warnings.warn(f"{int(docs.n_chars.isna().sum())} of {len(docs)} 10-Ks have no text on this machine "
                      "(run the agent's fetch_filing or keep data/raw/edgar): density uses per-10-K counts")

    info = man.set_index("accession")
    p = pas.copy()
    p["form"] = p.accession.map(info["form"]).fillna("10-K")
    p["filing_date"] = p.accession.map(info["filing_date"])
    p["file"] = p.accession.map(info["primary_doc"])
    p["quarter"] = p.fiscal_year.astype(int).astype(str) + "Q4"
    p["n_ai_sentences"] = 1  # Person A's extractor: one passage per AI sentence
    p["dup_of"] = np.nan

    if "guardrails" in lab.columns and len(lab):
        g = lab[lab.guardrails.astype(str).str.lower() == guardrails]
        lab = g if len(g) else lab
    lab = lab.drop_duplicates("passage_id", keep="last")
    return p, lab, docs
