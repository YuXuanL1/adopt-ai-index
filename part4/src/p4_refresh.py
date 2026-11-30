"""Part 4, step 5: the quarterly refresh in one command (see REFRESH.md for the full protocol).

  [1] backfill   new EDGAR filings -> documents manifest            (--backfill; needs network + SEC_USER_AGENT)
  [2] extract    team's Part 2 passage extractor                     (--extract-cmd "python src/part2_extract_ai_passages.py")
  [3] label gate passages without a category -> to_label.csv; STOP if too many are unlabelled
  [4] metrics    passages + labels + manifest -> firm_quarter_metrics.csv
  [5] index      frozen baseline -> index files                      (history is NOT rewritten)
  [6] checks     sensitivity, diagnostics, appendix tables, history-unchanged check vs. last vintage
  [7] vintage    copy outputs to out/vintages/<quarter>_<date>/ and write run_log.json

Usage
  python src/p4_refresh.py --passages ../outputs/part2/ai_passages.csv --labels data/passage_labels.csv \
      --documents data/documents.csv --firms data/firms.csv --out-dir out
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import p4_appendix  # noqa: E402
import p4_metrics  # noqa: E402
import p4_sensitivity  # noqa: E402
from p4_common import last_complete_quarter, load_config, write_csv  # noqa: E402
from p4_index import build  # noqa: E402


def history_check(new_idx: pd.DataFrame, vint_dir: Path, tol=0.05) -> dict:
    """Compare overlapping firm-quarters with the most recent earlier vintage."""
    prev = sorted([p for p in vint_dir.glob("*/index_firm_quarter.csv")])
    if not prev:
        return {"previous_vintage": None}
    old = pd.read_csv(prev[-1])
    j = old.merge(new_idx, on=["firm_id", "quarter"], suffixes=("_old", "_new"))
    diff = (j.index_old - j.index_new).abs()
    changed = j[diff > tol]
    return {"previous_vintage": prev[-1].parent.name, "overlap_firm_quarters": len(j),
            "changed_firm_quarters": len(changed), "max_abs_change": round(float(diff.max()), 3) if len(j) else 0,
            "changed_examples": changed[["firm_id", "quarter", "index_old", "index_new"]].head(10).to_dict("records")}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--passages", required=True)
    ap.add_argument("--labels")
    ap.add_argument("--documents")
    ap.add_argument("--firms", required=True)
    ap.add_argument("--config")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--last-quarter", help="default: last complete calendar quarter")
    ap.add_argument("--start-quarter")
    ap.add_argument("--backfill", action="store_true", help="run p4_backfill_edgar.py --download first")
    ap.add_argument("--extract-cmd", help="shell command that regenerates the passages file (Part 2 extractor)")
    ap.add_argument("--max-unlabelled", type=float, default=0.10, help="stop if more than this share of passages lack a category")
    ap.add_argument("--allow-unlabelled", action="store_true")
    ap.add_argument("--rebaseline", action="store_true", help="deliberate index revision: re-fit the baseline")
    ap.add_argument("--min-coverage", type=float)
    ap.add_argument("--baseline-first-n", type=int)
    a = ap.parse_args(argv)

    cfg = load_config(a.config)
    if a.min_coverage is not None:
        cfg["min_coverage"] = a.min_coverage
    if a.baseline_first_n:
        cfg["baseline"]["mode"], cfg["baseline"]["first_n"] = "first_n", a.baseline_first_n
    out = Path(a.out_dir)
    latest = out / "latest"
    lastq = a.last_quarter or (cfg["time"]["last_quarter"] if cfg["time"]["last_quarter"] != "auto" else last_complete_quarter())
    log = {"run_on": dt.datetime.now().isoformat(timespec="seconds"), "last_quarter": lastq, "steps": []}

    if a.backfill:
        import p4_backfill_edgar
        p4_backfill_edgar.main(["--firms", a.firms, "--manifest", a.documents or "data/documents.csv",
                                "--out-dir", str(latest), "--download"])
        log["steps"].append("backfill")
    if a.extract_cmd:
        subprocess.run(shlex.split(a.extract_cmd), check=True)
        log["steps"].append(f"extract: {a.extract_cmd}")

    p = p4_metrics.load_passages(a.passages, a.labels)
    unl = p[p["category"].isna()]
    write_csv(unl[[c for c in ["passage_id", "firm_id", "form", "filing_date", "section", "page"] if c in unl.columns]],
              latest / "to_label.csv")
    share = len(unl) / max(len(p), 1)
    log["unlabelled_share"] = round(share, 3)
    if share > a.max_unlabelled and not a.allow_unlabelled:
        raise SystemExit(f"{share:.0%} of passages have no category (limit {a.max_unlabelled:.0%}). "
                         f"Code the passages in {latest/'to_label.csv'} (Part 2/3), or pass --allow-unlabelled "
                         "to build a provisional index from density only.")

    d, src = p4_metrics.load_documents(a.documents, p)
    p4_metrics.assign_quarters(p, d, cfg["time"]["date_basis"])
    m, ev = p4_metrics.compute_metrics(p, d, cfg, lastq, a.start_quarter, src)
    write_csv(m, latest / "firm_quarter_metrics.csv")
    write_csv(ev, latest / "evidence_map.csv")
    firms = pd.read_csv(a.firms)
    res = build(m, firms, cfg, latest, a.rebaseline)
    log["baseline"] = res["params_status"]
    sens = p4_sensitivity.run(m, firms, cfg, latest, res["params"])
    p4_appendix.write_appendix(latest, cfg, [x for x in [a.passages, a.labels, a.documents, a.firms] if x])

    vroot = out / "vintages"
    log["history_check"] = history_check(res["index"], vroot)
    vdir = vroot / f"{lastq}_{dt.date.today().isoformat()}"
    if vdir.exists():
        shutil.rmtree(vdir)
    shutil.copytree(latest, vdir)
    log.update({"firms": int(m.firm_id.nunique()), "firm_quarters": len(m), "length_source": src,
                "scored_share": sens["diagnostics"]["share_firm_quarters_scored"], "vintage": str(vdir)})
    (vdir / "run_log.json").write_text(json.dumps(log, indent=1, default=str))
    (latest / "run_log.json").write_text(json.dumps(log, indent=1, default=str))
    hc = log["history_check"]
    print(f"refresh {lastq}: {log['firms']} firms, {log['firm_quarters']} firm-quarters, baseline {log['baseline']}; "
          f"history check: {hc.get('changed_firm_quarters', 'n/a')} changed vs {hc.get('previous_vintage')}; -> {vdir}")


if __name__ == "__main__":
    main()
