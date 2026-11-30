"""PART 2 - Draw the gold-set passages and write two blank labeling sheets (coder #1 = B, coder #2 = C).

Both coders label the SAME passages on their own (category, framing, specificity, evidence quote).
Their agreement (Cohen's kappa) shows the taxonomy is usable; the agreed labels become
eval/gold_labels.csv, the answer key for the agent. This script never fills in a label.

Sample: unique passages (dup_of empty) from outputs/part2/ai_passages.csv, limited to the TP3 scope
(forms and fiscal_years in data/part2_settings.json), spread across firm x fiscal year in proportion
to how many passages each has (at least one per group while the size allows). Fixed seed; rows are
shuffled once so coders don't work firm by firm, and both sheets use the same order.

Outputs (outputs/part2/ - not committed: the text column is verbatim filing text):
  gold_coder1.csv, gold_coder2.csv   identical, blank label columns
  gold_rating_guide.md               categories, talk/plan/use rules and specificity rubric from data/

The sheets are protected: if they exist the script stops (a coder may have started).
--force archives the old sheets to outputs/part2/archive/ first.

Run:
  python src/part2_gold_sample.py                  size from settings (gold_sample_size, 60)
  python src/part2_gold_sample.py --forms all      fallback: any form (e.g. before the 10-K pull)
  python src/part2_gold_sample.py --force          replace existing sheets (old ones archived)
"""
from __future__ import annotations

import argparse
import random
import shutil
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from config import DATA
from part2_common import PART2_OUT, load_settings, read_csv, write_csv

LABEL_COLS = ["category", "framing", "specificity", "evidence_quote", "coder_notes"]
SHEET_COLS = ["gold_id", "passage_id", "firm_id", "fiscal_year", "form", "section", "page", "text"] + LABEL_COLS
SHEETS = ("gold_coder1.csv", "gold_coder2.csv")
SPEC_ELEMENTS = ("(a) business area or purpose, (b) concrete function - what the AI does, (c) named tool, model or "
                 "vendor, (d) number for scale (users, use cases, volume), (e) measured outcome attributed to AI")


def in_scope(p: dict, forms: list | None, years: list | None) -> bool:
    if (p.get("dup_of") or "").strip():
        return False
    if forms and p.get("form") not in forms:
        return False
    if years:
        try:
            return years[0] <= int(p.get("fiscal_year")) <= years[-1]
        except (TypeError, ValueError):
            return False
    return True


def allocate(group_sizes: dict, n: int) -> dict:
    """Split n across groups in proportion to size (largest remainder), at least 1 each if n allows."""
    total = sum(group_sizes.values())
    if total <= n:
        return dict(group_sizes)
    keys = sorted(group_sizes)
    base = {k: 1 if n >= len(keys) else 0 for k in keys}
    left = n - sum(base.values())
    share = {k: left * group_sizes[k] / total for k in keys}
    alloc = {k: min(base[k] + int(share[k]), group_sizes[k]) for k in keys}
    order = sorted(keys, key=lambda k: share[k] - int(share[k]), reverse=True)
    i = 0
    while sum(alloc.values()) < n and i < 10 * len(keys) * n:
        k = order[i % len(order)]
        if alloc[k] < group_sizes[k]:
            alloc[k] += 1
        i += 1
    return alloc


def draw_sample(passages: list[dict], n: int, seed: int) -> list[dict]:
    groups = defaultdict(list)
    for p in passages:
        groups[(p["firm_id"], str(p.get("fiscal_year", "")))].append(p)
    alloc = allocate({k: len(v) for k, v in groups.items()}, n)
    rng = random.Random(seed)
    picked = []
    for key in sorted(groups):
        rows = sorted(groups[key], key=lambda r: r["passage_id"])
        picked += rng.sample(rows, alloc[key])
    rng.shuffle(picked)
    return picked


def sheet_rows(sample: list[dict]) -> list[dict]:
    return [{"gold_id": f"G{i:03d}", **{c: p.get(c, "") for c in SHEET_COLS[1:] if c not in LABEL_COLS},
             **{c: "" for c in LABEL_COLS}} for i, p in enumerate(sample, 1)]


def rating_guide(taxonomy: list[dict], framing: list[dict], rubric: list[dict]) -> str:
    out = ["# Gold-set labeling guide", "",
           "Label every row on your own - do not discuss passages with the other coder until both sheets are done.",
           "Judge from the passage text only. Use `coder_notes` for doubts.", "",
           "| Column | What to enter |", "|---|---|",
           "| `category` | ONE category id (C00-C12): what the passage is mainly about |",
           "| `framing` | `talk`, `plan` or `use`: the status the firm claims - must be allowed for the category |",
           "| `specificity` | 1-5, for the claim about that category |",
           "| `evidence_quote` | the one sentence that decided your label, copied exactly from `text` |", "",
           "## Categories", "", "| ID | Category | Allowed framing | Definition |", "|---|---|---|---|"]
    if not taxonomy:
        out.append("| - | data/taxonomy.csv is empty | | |")
    for t in taxonomy:
        out.append(f"| {t['category_id']} | {t['category']} | {t.get('allowed_framing', '')} | {t['definition']} |")
    out += ["", "Full include/exclude rules: see the taxonomy document.", "", "## Framing: talk, plan or use", ""]
    for f in framing:
        out += [f"### {f['framing']} - {f['label']}", "", f["definition"], "", f"**Rules.** {f['decision_rules']}", ""]
    out += ["## Specificity", "", "| Score | Label | Definition | Needs |", "|---|---|---|---|"]
    out += [f"| {r['score']} | {r['label']} | {r['definition']} | {r['required_elements']} |" for r in rubric]
    out += ["", f"Elements: {SPEC_ELEMENTS}.", "Count only what the passage states. A target is not an outcome (max 4). "
            "C00 passages get specificity 1.", ""]
    return "\n".join(out)


def main() -> None:
    settings = load_settings()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--n", type=int, default=settings.get("gold_sample_size", 60))
    ap.add_argument("--seed", type=int, default=settings.get("seed", 0))
    ap.add_argument("--forms", nargs="*", help="forms to draw from (default: settings 'forms'; 'all' = any)")
    ap.add_argument("--passages", type=Path, default=PART2_OUT / "ai_passages.csv")
    ap.add_argument("--out", type=Path, default=PART2_OUT)
    ap.add_argument("--force", action="store_true", help="replace existing sheets (archived first)")
    args = ap.parse_args()

    passages = read_csv(args.passages)
    if not passages:
        raise SystemExit(f"No passages in {args.passages}. Run src/part2_extract_ai_passages.py first.")
    forms = args.forms if args.forms is not None else settings.get("forms")
    forms = None if not forms or forms == ["all"] else forms
    years = None if forms is None else settings.get("fiscal_years")       # --forms all also lifts the year limit
    pool = [p for p in passages if in_scope(p, forms, years)]

    sheets = [args.out / s for s in SHEETS]
    existing = [s for s in sheets if s.exists()]
    if existing and not args.force:
        raise SystemExit("Gold sheets already exist (a coder may have started):\n  " + "\n  ".join(map(str, existing))
                         + "\nUse --force to replace them (old copies are archived).")
    if existing:
        arch = args.out / "archive"
        arch.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        for s in existing:
            shutil.move(str(s), arch / f"{s.stem}_{stamp}.csv")
            print(f"Archived {s.name} -> archive/{s.stem}_{stamp}.csv")

    sample = draw_sample(pool, args.n, args.seed)
    rows = sheet_rows(sample)
    for s in sheets:
        write_csv(s, rows, SHEET_COLS)
    guide = rating_guide(read_csv(DATA / "taxonomy.csv"), read_csv(DATA / "framing_rules.csv"),
                         read_csv(DATA / "specificity_rubric.csv"))
    (args.out / "gold_rating_guide.md").write_text(guide, encoding="utf-8")

    print(f"Passages: {len(passages)}; in scope (unique, forms {', '.join(forms) if forms else 'all'}"
          f"{f', FY{years[0]}-{years[-1]}' if years else ''}): {len(pool)}. Drew {len(rows)} (seed {args.seed}).")
    groups = defaultdict(int)
    for p in sample:
        groups[(p["firm_id"], p.get("fiscal_year", ""), p["form"])] += 1
    for (firm, fy, form), k in sorted(groups.items()):
        print(f"  {firm:<6} FY{fy:<6} {form:<8} {k}")
    if len(rows) < args.n:
        print(f"WARNING: only {len(rows)} passages in scope (asked for {args.n}). Wait for more filings or use --forms all.")
    if len({p['firm_id'] for p in sample}) <= 1:
        print("WARNING: one firm only - the gold set will not cover the other firms in the TP3 scope")
    print(f"Wrote {sheets[0]}, {sheets[1]} and {args.out / 'gold_rating_guide.md'}")
    print("Give one sheet to each coder. They fill category, framing, specificity, evidence_quote - independently.")


if __name__ == "__main__":
    main()
