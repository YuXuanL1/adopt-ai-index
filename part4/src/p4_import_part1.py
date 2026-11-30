"""Convert the team's Part 1 / Part 1.5 outputs into Part 4 inputs.

  outputs/part1/edgar_manifest.csv   -> data/documents.csv  (one row per downloaded FILE, incl. zero-AI-hit files)
  outputs/part15/firm_universe.csv   -> data/firms_team.csv (firm_id, firm_name, sectors = final_sectors, ...)

Document length (n_chars), the denominator of density, is taken from the best source available:
  1. part2_positions      - files with AI passages: char_start / position_pct, i.e. the length of the
                            text Part 2 actually searched (exactly consistent with the hit counts)
  2. raw_measured         - files with no passages, measured from data/raw/edgar, scaled by the median
                            (Part 2 length / measured length) ratio of files that have both
  3. imputed_same_form    - if the raw file is not found: median length of the same firm, form and
                            file role (8-K cover / EX-99.1 release / EX-99.2 supplement)
The source of every length is kept in the `length_source` column.

Usage (from inside part4/):
  python src/p4_import_part1.py --project "../ai_adoption_index" --passages ../ai_passages.csv
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from p4_backfill_edgar import text_length  # noqa: E402
from p4_common import is_quarter, quarter_of, write_csv  # noqa: E402


def file_role(form: str, name: str) -> str:
    if str(form).upper() != "8-K":
        return "main"
    n = name.lower()
    if re.search(r"ex[-_]?99[-_.]?2|ex992|supplement", n):
        return "ex99_2_supplement"
    if re.search(r"ex[-_]?99[-_.]?1|ex991|exhibit991|narrative|press", n):
        return "ex99_1_release"
    return "cover"


def measure(path: Path) -> float:
    if path.suffix.lower() == ".pdf":
        n = text_length(path)  # needs `pdftotext` (brew install poppler); falls back to pypdf
        if not n:
            try:
                from pypdf import PdfReader
                n = sum(len(pg.extract_text() or "") for pg in PdfReader(str(path)).pages)
            except Exception:
                n = 0
        return float(n) or np.nan
    return float(text_length(path)) or np.nan


def find_raw(raw_dir: Path | None, accession: str, name: str, index: dict) -> Path | None:
    if raw_dir is None:
        return None
    hits = index.get(name, [])
    acc_digits = accession.replace("-", "")
    for h in hits:  # prefer the copy stored under this filing's accession
        if accession in str(h) or acc_digits in str(h):
            return h
    return hits[0] if len(hits) == 1 else None


def convert_manifest(manifest: pd.DataFrame, passages: pd.DataFrame | None, raw_dir: Path | None) -> pd.DataFrame:
    m = manifest.copy()
    m["file"] = m["files"].astype(str).str.split(";")
    d = m.explode("file").reset_index(drop=True)
    d["file"] = d["file"].str.strip()
    d = d[d["file"] != ""]
    d["role"] = [file_role(f, n) for f, n in zip(d.form, d.file)]
    d["period_quarter"] = [p if is_quarter(p) else (quarter_of(r) if isinstance(r, str) and r else "")
                           for p, r in zip(d["period"], d.get("report_date", ""))]

    # 1. Part 2's own text length, from passage positions
    est = pd.Series(dtype=float)
    if passages is not None and {"char_start", "position_pct"} <= set(passages.columns):
        q = passages[passages.position_pct.fillna(0) > 0.5]
        est = (q.char_start / (q.position_pct / 100)).groupby([q.accession, q.file]).median()
    key = list(zip(d.accession, d.file))
    d["n_part2"] = [est.get(k, np.nan) for k in key]

    # 2. measured from raw files
    index = {}
    if raw_dir is not None and raw_dir.exists():
        for p in raw_dir.rglob("*"):
            if p.is_file():
                index.setdefault(p.name, []).append(p)
    paths = [find_raw(raw_dir, a, f, index) for a, f in key]
    d["local_path"] = [str(p) if p else "" for p in paths]
    d["n_measured"] = [measure(p) if p else np.nan for p in paths]
    d["ext"] = d.file.str.lower().str.extract(r"(\.\w+)$")[0]
    both = d.dropna(subset=["n_part2", "n_measured"])
    ratio = (both.n_part2 / both.n_measured).groupby(both.ext).median() if len(both) else pd.Series(dtype=float)

    n, src = [], []
    for r in d.itertuples():
        if pd.notna(r.n_part2):
            n.append(r.n_part2); src.append("part2_positions")
        elif pd.notna(r.n_measured):
            n.append(r.n_measured * ratio.get(r.ext, 1.0)); src.append("raw_measured")
        else:
            n.append(np.nan); src.append("")
    d["n_chars"], d["length_source"] = n, src

    # 3. impute from the same firm / form / file role
    med = d.dropna(subset=["n_chars"]).groupby(["firm_id", "form", "role"])["n_chars"].median()
    miss = d.n_chars.isna()
    d.loc[miss, "n_chars"] = [med.get((f, fo, ro), np.nan) for f, fo, ro in zip(d.firm_id[miss], d.form[miss], d.role[miss])]
    d.loc[miss & d.n_chars.notna(), "length_source"] = "imputed_same_form"
    d.loc[d.n_chars.isna(), "length_source"] = "unknown (excluded from density)"
    d["n_chars"] = d["n_chars"].round()
    cols = ["firm_id", "firm_name", "cik", "accession", "file", "form", "role", "filing_date", "report_date",
            "period_quarter", "n_chars", "length_source", "local_path", "index_url"]
    return d[[c for c in cols if c in d.columns]]


def convert_universe(u: pd.DataFrame) -> pd.DataFrame:
    sectors = u["final_sectors"].where(u["final_sectors"].notna() & (u["final_sectors"].astype(str) != ""), u.get("sectors"))
    return pd.DataFrame({"firm_id": u.firm_id, "firm_name": u.get("name", u.firm_id), "sectors": sectors,
                         "primary_sector": u.get("primary_sector"),
                         "public": u.get("sec_filer", "").astype(str).str.lower().eq("yes"),
                         "ticker": u.get("ticker"), "cik": u.get("cik"), "notes": u.get("notes")})


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="team project folder (contains outputs/part1 and data/raw/edgar)")
    ap.add_argument("--manifest")
    ap.add_argument("--universe")
    ap.add_argument("--raw-dir")
    ap.add_argument("--passages", help="Part 2 ai_passages.csv (gives exact lengths for files with AI hits)")
    ap.add_argument("--out-docs", default="data/documents.csv")
    ap.add_argument("--out-firms", default="data/firms_team.csv")
    a = ap.parse_args(argv)
    proj = Path(a.project) if a.project else None
    man = Path(a.manifest) if a.manifest else proj / "outputs/part1/edgar_manifest.csv"
    uni = Path(a.universe) if a.universe else (proj / "outputs/part15/firm_universe.csv" if proj else None)
    raw = Path(a.raw_dir) if a.raw_dir else (proj / "data/raw/edgar" if proj else None)

    passages = pd.read_csv(a.passages) if a.passages else None
    docs = convert_manifest(pd.read_csv(man), passages, raw)
    write_csv(docs, Path(a.out_docs))
    print(f"documents: {len(docs)} files from {docs.accession.nunique()} filings, {docs.firm_id.nunique()} firms -> {a.out_docs}")
    print("  length sources: " + ", ".join(f"{k} {v}" for k, v in docs.length_source.value_counts().items()))
    if raw is None or not raw.exists():
        print(f"  note: raw folder not found ({raw}); files without AI passages got imputed lengths")
    if uni and uni.exists():
        firms = convert_universe(pd.read_csv(uni))
        write_csv(firms, Path(a.out_firms))
        print(f"firms: {len(firms)} -> {a.out_firms}")


if __name__ == "__main__":
    main()
