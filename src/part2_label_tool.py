"""PART 2 - A one-file labeling tool (HTML) for a gold-set coder, and a way to bring the labels back.

The tool shows one passage at a time with the category list, talk/plan/use buttons (framings the
category does not allow are disabled), the 1-5 specificity rubric and the codebook in a side panel.
Selecting text in the passage fills the evidence quote. It runs the same checks as part2_kappa.py.
It never suggests a label. Work is kept in the browser as you go; Export CSV saves a sheet with
the exact columns of gold_coder<N>.csv.

The HTML embeds the passage text, so it stays in outputs/part2/ (not committed).

Run:
  python src/part2_label_tool.py --coder 1          -> outputs/part2/label_tool_coder1.html (open in a browser)
  python src/part2_label_tool.py --coder 2          -> outputs/part2/label_tool_coder2.html (send to coder 2)
  python src/part2_label_tool.py --coder 1 --import ~/Downloads/gold_coder1.csv
        checks the exported sheet against the gold set and copies it to outputs/part2/gold_coder1.csv
        (the previous sheet is archived to outputs/part2/archive/ first)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path

from config import DATA
from part2_common import PART2_OUT, read_csv, write_csv
from part2_gold_sample import LABEL_COLS, SHEET_COLS, SHEETS, SPEC_ELEMENTS

TEMPLATE = Path(__file__).with_name("part2_label_tool_template.html")
TAX_KEYS = ("category_id", "category", "definition", "include_rules", "exclude_rules", "allowed_framing")


def sample_key(rows: list[dict]) -> str:
    """Short id of the gold set (which passages, in which order): browser storage is kept per sample."""
    return hashlib.sha1("|".join(f"{r['gold_id']}={r['passage_id']}" for r in rows).encode()).hexdigest()[:10]


def build_html(rows: list[dict], coder: int, taxonomy: list[dict], framing: list[dict], rubric: list[dict],
               template: str) -> str:
    data = {
        "coder": coder, "coder_name": {1: "B", 2: "C"}.get(coder, ""), "filename": SHEETS[coder - 1],
        "sample_key": sample_key(rows), "columns": SHEET_COLS, "spec_elements": SPEC_ELEMENTS,
        "rows": [{c: r.get(c, "") for c in SHEET_COLS} for r in rows],
        "taxonomy": [{k: t.get(k, "") for k in TAX_KEYS} for t in taxonomy],
        "framing": [{k: f.get(k, "") for k in ("framing", "label", "definition", "decision_rules")} for f in framing],
        "rubric": [{k: s.get(k, "") for k in ("score", "label", "definition", "required_elements")} for s in rubric],
    }
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")       # cannot close the <script> early
    return template.replace("__DATA__", blob)


def check_import(exported: list[dict], sheet: list[dict]) -> list[str]:
    """Why an exported sheet does not fit the gold set; [] when it does."""
    if not exported:
        return ["the file is empty or not a CSV"]
    missing_cols = [c for c in ["gold_id", "passage_id"] + LABEL_COLS if c not in exported[0]]
    if missing_cols:
        return ["missing columns: " + ", ".join(missing_cols)]
    want = [(r["gold_id"], r["passage_id"]) for r in sheet]
    got = [(r["gold_id"], r["passage_id"]) for r in exported]
    if sorted(want) != sorted(got):
        return [f"rows do not match the gold set ({len(got)} rows in the file, {len(want)} in the sheet, "
                f"{len(set(want) & set(got))} in common)"]
    return []


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--coder", type=int, choices=[1, 2], required=True)
    ap.add_argument("--sheets", type=Path, default=PART2_OUT)
    ap.add_argument("--out", type=Path, help="HTML path (default: <sheets>/label_tool_coder<N>.html)")
    ap.add_argument("--import", dest="imp", type=Path, help="exported CSV to check and copy into the sheet")
    args = ap.parse_args()

    sheet_path = args.sheets / SHEETS[args.coder - 1]
    sheet = read_csv(sheet_path)
    if not sheet:
        raise SystemExit(f"No sheet at {sheet_path}. Run src/part2_gold_sample.py first.")

    if args.imp:
        exported = read_csv(args.imp.expanduser())
        problems = check_import(exported, sheet)
        if problems:
            raise SystemExit(f"Not imported - {args.imp}: " + "; ".join(problems))
        by_id = {r["gold_id"]: r for r in exported}
        rows = [{**r, **{c: by_id[r["gold_id"]].get(c, "") for c in LABEL_COLS}} for r in sheet]   # keep sheet text
        arch = args.sheets / "archive"
        arch.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        shutil.copy2(sheet_path, arch / f"{sheet_path.stem}_{stamp}.csv")
        write_csv(sheet_path, rows, SHEET_COLS)
        done = sum(all((r.get(c) or "").strip() for c in LABEL_COLS[:4]) for r in rows)
        print(f"Imported {args.imp} -> {sheet_path}: {done}/{len(rows)} rows fully labelled "
              f"(previous sheet archived as archive/{sheet_path.stem}_{stamp}.csv).")
        print("Next: python src/part2_kappa.py once both coders are done.")
        return

    if not TEMPLATE.exists():
        raise SystemExit(f"Missing template {TEMPLATE}")
    taxonomy, framing, rubric = (read_csv(DATA / f) for f in ("taxonomy.csv", "framing_rules.csv",
                                                               "specificity_rubric.csv"))
    if not taxonomy or not framing or not rubric:
        raise SystemExit("data/taxonomy.csv, framing_rules.csv and specificity_rubric.csv are all needed.")
    out = args.out or args.sheets / f"label_tool_coder{args.coder}.html"
    out.write_text(build_html(sheet, args.coder, taxonomy, framing, rubric, TEMPLATE.read_text(encoding="utf-8")),
                   encoding="utf-8")
    done = sum(all((r.get(c) or "").strip() for c in LABEL_COLS[:4]) for r in sheet)
    print(f"Wrote {out} ({len(sheet)} passages, {done} already labelled in the sheet).")
    print("Open it in a browser. When done: Export CSV, then")
    print(f"  python src/part2_label_tool.py --coder {args.coder} --import ~/Downloads/{SHEETS[args.coder - 1]}")


if __name__ == "__main__":
    main()
