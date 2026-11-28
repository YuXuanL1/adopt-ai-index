"""Bundle Part 4 outputs into ONE small JSON file for a dashboard / Figma Make prototype.

Usage (from inside part4/):
  python src/p4_dashboard_export.py --out-dir out --passages ../ai_passages.csv
  -> out/latest/dashboard_data.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd


def clean(v):
    return None if v is None or (isinstance(v, float) and pd.isna(v)) else v


def r(x, n=2):
    return None if pd.isna(x) else round(float(x), n)


def export(latest: Path, passages: Path | None, n_evidence: int = 8) -> dict:
    idx = pd.read_csv(latest / "index_firm_quarter.csv")
    met = pd.read_csv(latest / "firm_quarter_metrics.csv")
    peers = pd.read_csv(latest / "peer_groups.csv")
    bysec = pd.read_csv(latest / "index_firm_sector_quarter.csv")
    ev = pd.read_csv(latest / "evidence_map.csv") if (latest / "evidence_map.csv").exists() else None
    pas = pd.read_csv(passages) if passages and Path(passages).exists() else None
    dens = [c for c in met.columns if c.startswith("density_")]
    comps = [c for c in idx.columns if c.startswith("z_")]
    out = {"meta": {"index_scale": "100 = baseline average; index = 100 + 10 x average z",
                    "window": "trailing 12 months, filing-date basis",
                    "components": [c[2:] for c in comps]}, "firms": []}
    for fid, g in idx.sort_values("quarter").groupby("firm_id"):
        g = g.merge(met, on=["firm_id", "quarter"], how="left")
        from p4_common import qi as _qi
        prev = dict(zip(g.quarter.map(_qi), g["index"]))
        g["yoy"] = [v - prev[_qi(q) - 4] if (_qi(q) - 4) in prev else float("nan") for q, v in zip(g.quarter, g["index"])]
        last = g.iloc[-1]
        ranks = {}
        for sec, s in bysec[bysec.quarter == last.quarter].groupby("sector"):
            s = s.dropna(subset=["index"]).sort_values("index", ascending=False).reset_index(drop=True)
            if fid in set(s.firm_id):
                ranks[sec] = f"{int(s.index[s.firm_id == fid][0]) + 1} of {len(s)}"
        allq = idx[idx.quarter == last.quarter].dropna(subset=["index"]).sort_values("index", ascending=False).reset_index(drop=True)
        series = [{"quarter": row.quarter, "fiscal_year": int(row.fiscal_year) if "fiscal_year" in g and row.fiscal_year == row.fiscal_year else None, "index": r(row["index"], 1), "yoy_change": r(row.yoy, 1),
                   "coverage": r(row.coverage, 2), "unique_passages": int(row.n_unique), "documents": int(row.n_docs),
                   "density_by_form": {c.replace("density_", ""): r(row[c]) for c in dens},
                   "component_z": {c[2:]: r(row[c]) for c in comps}} for _, row in g.iterrows()]
        evid = []
        if ev is not None and pas is not None:
            ids = ev[(ev.firm_id == fid) & (ev.quarter == last.quarter) & ev.counted_as_unique].passage_id
            p = pas[pas.passage_id.isin(ids)]
            if "framing" in p.columns:  # show verified 'use' passages first, most specific first
                p = p.assign(_u=(p.framing == "use").astype(int)).sort_values(["_u", "specificity", "filing_date"], ascending=False)
            else:
                p = p.sort_values("filing_date", ascending=False)
            p = p.head(n_evidence)
            for row in p.itertuples():
                evid.append({"passage_id": row.passage_id, "form": row.form, "filing_date": row.filing_date,
                             "section": clean(getattr(row, "section", None)), "excerpt": str(row.text)[:240],
                             "category": clean(getattr(row, "category", None)),
                             "framing": clean(getattr(row, "framing", None)),
                             "specificity": clean(getattr(row, "specificity", None))})
        out["firms"].append({
            "firm_id": fid, "firm_name": last.get("firm_name"), "sectors": str(last.get("sectors", "")).split(";"),
            "latest": {"quarter": last.quarter, "index": r(last["index"], 1), "yoy_change": r(last.yoy, 1),
                       "coverage": r(last.coverage, 2), "unique_passages": int(last.n_unique),
                       "industry_rank": f"{int(allq.index[allq.firm_id == fid][0]) + 1} of {len(allq)}" if fid in set(allq.firm_id) else None,
                       "sector_ranks": ranks},
            "series": series, "latest_evidence": evid})
    out["peer_average"] = [{"sector": row.sector, "quarter": row.quarter, "mean": r(row.peer_mean, 1),
                            "n_firms": int(row.n_firms)} for row in peers.itertuples()]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--passages")
    a = ap.parse_args(argv)
    latest = Path(a.out_dir) / "latest"
    data = export(latest, a.passages)
    path = latest / "dashboard_data.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False, allow_nan=False))
    print(f"wrote {path} ({path.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
