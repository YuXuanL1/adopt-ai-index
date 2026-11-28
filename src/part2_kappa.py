"""PART 2 - Compare the two gold-set coders (Cohen's kappa), list disagreements, build eval/gold_labels.csv.

Step 1 (default): after B and C have labelled their sheets on their own
  - checks each sheet: valid category, framing allowed for that category, specificity 1-5,
    evidence_quote copied from the passage text
  - Cohen's kappa for category and framing; weighted kappa for specificity (1 vs 2 is a smaller
    miss than 1 vs 5); plain % agreement next to each
  - outputs/part2/gold_agreement.md        the report (kappa, coverage, problems, common confusions)
  - outputs/part2/gold_disagreements.csv   rows where the coders differ on category, framing or
                                           specificity, with blank final_* columns for the
                                           discussion. Re-running keeps final_* already filled in.

Step 2 (--finalize): after B and C agree on every disagreement and fill the final_* columns
  - eval/gold_labels.csv: one row per passage = the shared label where both coders agreed,
    otherwise the final_* label. Refuses (writes nothing) while a row is unresolved or invalid.

The script never invents a label. Both steps print a coverage summary and handle missing files.

Run:
  python src/part2_kappa.py              # report + disagreements sheet
  python src/part2_kappa.py --finalize   # write eval/gold_labels.csv
"""
from __future__ import annotations

import argparse
import re
from collections import Counter
from pathlib import Path

from config import DATA, ROOT
from part2_common import PART2_OUT, read_csv, write_csv

FIELDS = ("category", "framing", "specificity")
FRAMINGS = ("talk", "plan", "use")
META = ["gold_id", "passage_id", "firm_id", "fiscal_year", "form", "section"]
FINAL = ["final_category", "final_framing", "final_specificity", "final_evidence_quote", "resolution_notes"]
DISAGREE_COLS = META + ["differs"] + [f"{c}_{f}" for c in ("c1", "c2") for f in (*FIELDS, "evidence_quote", "notes")] \
    + FINAL + ["text"]
GOLD_COLS = META + ["category", "framing", "specificity", "evidence_quote", "quote_verified", "resolution",
                    "rationale", "taxonomy_version"]
BANDS = ((0.0, "poor"), (0.20, "slight"), (0.40, "fair"), (0.60, "moderate"), (0.80, "substantial"),
         (1.01, "almost perfect"))                                                    # Landis & Koch (1977)


# ------------------------------------------------------------------ statistics
def cohen_kappa(a: list, b: list, weights: str | None = None, levels: list | None = None) -> float | None:
    """Cohen's kappa for two raters over the same items. weights: None, 'linear' or 'quadratic'
    (ordered levels needed). None when undefined (no items, or both raters use one same value)."""
    if not a or len(a) != len(b):
        return None
    cats = list(levels) if levels else sorted(set(a) | set(b), key=str)
    idx = {c: i for i, c in enumerate(cats)}
    k, n = len(cats), len(a)
    if k < 2:
        return None
    w = [[0.0 if i == j else 1.0 for j in range(k)] for i in range(k)]
    if weights in ("linear", "quadratic"):
        p = 1 if weights == "linear" else 2
        w = [[(abs(i - j) / (k - 1)) ** p for j in range(k)] for i in range(k)]
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[idx[x]][idx[y]] += 1 / n
    ra = [sum(row) for row in obs]
    rb = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    d_obs = sum(w[i][j] * obs[i][j] for i in range(k) for j in range(k))
    d_exp = sum(w[i][j] * ra[i] * rb[j] for i in range(k) for j in range(k))
    if d_exp == 0:
        return None
    return 1 - d_obs / d_exp


def band(kappa: float | None) -> str:
    if kappa is None:
        return "n/a"
    if kappa < 0:
        return "poor"
    return next(label for top, label in BANDS[1:] if kappa <= top)


# ------------------------------------------------------------------ checks
def norm(s: str) -> str:
    s = (s or "").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("—", "-").replace("–", "-").replace(" ", " ")
    return re.sub(r"\s+", " ", s).strip().casefold()


def quote_found(quote: str, text: str) -> bool:
    q = norm(quote).strip('"').strip()
    return bool(q) and q in norm(text)


def spec_value(v) -> int | None:
    try:
        x = int(str(v).strip())
    except ValueError:
        return None
    return x if 1 <= x <= 5 else None


def label_problems(category: str, framing: str, specificity: str, quote: str, text: str,
                   allowed: dict) -> list[str]:
    """Why a (category, framing, specificity, quote) label is invalid; [] when it is fine."""
    out = []
    cat, fr = (category or "").strip().upper(), (framing or "").strip().lower()
    if cat not in allowed:
        out.append(f"unknown category '{category}'")
    if fr not in FRAMINGS:
        out.append(f"framing '{framing}' is not talk/plan/use")
    elif cat in allowed and fr not in allowed[cat]:
        out.append(f"{cat} allows only {'/'.join(allowed[cat])}, not {fr}")
    if spec_value(specificity) is None:
        out.append(f"specificity '{specificity}' is not 1-5")
    elif cat == "C00" and spec_value(specificity) != 1:
        out.append("C00 passages get specificity 1")
    if not (quote or "").strip():
        out.append("evidence_quote is empty")
    elif not quote_found(quote, text):
        out.append("evidence_quote not found in the passage text")
    return out


def allowed_framing(taxonomy: list[dict]) -> dict[str, list[str]]:
    return {t["category_id"].strip().upper(): [f.strip() for f in (t.get("allowed_framing") or "talk;plan;use").split(";")
                                               if f.strip()] for t in taxonomy}


def is_labelled(r: dict) -> bool:
    return all((r.get(f) or "").strip() for f in FIELDS)


def clean(r: dict) -> dict:
    """Comparable values: category upper-case, framing lower-case, specificity int (or raw text)."""
    s = spec_value(r.get("specificity"))
    return {"category": (r.get("category") or "").strip().upper(),
            "framing": (r.get("framing") or "").strip().lower(),
            "specificity": s if s is not None else (r.get("specificity") or "").strip()}


# ------------------------------------------------------------------ step 1: compare
def pair_rows(c1: list[dict], c2: list[dict]) -> tuple[list[tuple[dict, dict]], list[str]]:
    """Match the two sheets on gold_id; report rows that do not line up."""
    issues = []
    by2 = {r["gold_id"]: r for r in c2}
    pairs = []
    for r in c1:
        o = by2.get(r["gold_id"])
        if o is None:
            issues.append(f"{r['gold_id']} is in coder 1's sheet only")
        elif o.get("passage_id") != r.get("passage_id"):
            issues.append(f"{r['gold_id']}: passage_id differs ({r.get('passage_id')} vs {o.get('passage_id')})")
        else:
            pairs.append((r, o))
    issues += [f"{g} is in coder 2's sheet only" for g in by2.keys() - {r["gold_id"] for r in c1}]
    return pairs, issues


def compare(c1: list[dict], c2: list[dict], taxonomy: list[dict]) -> dict:
    allowed = allowed_framing(taxonomy)
    pairs, issues = pair_rows(c1, c2)
    both = [(a, b) for a, b in pairs if is_labelled(a) and is_labelled(b)]
    stats = {}
    for f in FIELDS:
        xa, xb = [clean(a)[f] for a, b in both], [clean(b)[f] for a, b in both]
        if f == "specificity":
            ok = [(x, y) for x, y in zip(xa, xb) if isinstance(x, int) and isinstance(y, int)]
            xa, xb = [x for x, _ in ok], [y for _, y in ok]
            k = cohen_kappa(xa, xb, "quadratic", levels=[1, 2, 3, 4, 5])
        else:
            k = cohen_kappa(xa, xb)
        agree = sum(x == y for x, y in zip(xa, xb))
        stats[f] = {"n": len(xa), "agree": agree, "pct": agree / len(xa) if xa else None, "kappa": k}
    problems = []
    for who, rows in (("coder 1", c1), ("coder 2", c2)):
        for r in rows:
            if is_labelled(r):
                for p in label_problems(r["category"], r["framing"], r["specificity"], r.get("evidence_quote", ""),
                                        r.get("text", ""), allowed):
                    problems.append((who, r["gold_id"], p))
    disagree = []
    for a, b in both:
        ca, cb = clean(a), clean(b)
        diff = [f for f in FIELDS if ca[f] != cb[f]]
        if diff:
            disagree.append((a, b, diff))
    confusions = Counter((clean(a)["category"], clean(b)["category"]) for a, b, d in disagree if "category" in d)
    framing_conf = Counter((clean(a)["framing"], clean(b)["framing"]) for a, b, d in disagree if "framing" in d)
    return {"pairs": pairs, "both": both, "issues": issues, "stats": stats, "problems": problems,
            "disagree": disagree, "confusions": confusions, "framing_conf": framing_conf,
            "labelled": (sum(map(is_labelled, c1)), sum(map(is_labelled, c2)))}


def disagreement_rows(disagree: list, previous: list[dict]) -> list[dict]:
    """One row per disagreement; final_* already filled in a previous run are kept (matched on gold_id)."""
    kept = {r["gold_id"]: r for r in previous}
    rows = []
    for a, b, diff in disagree:
        row = {c: a.get(c, "") for c in META}
        row["differs"] = ";".join(diff)
        for tag, r in (("c1", a), ("c2", b)):
            for f in (*FIELDS, "evidence_quote"):
                row[f"{tag}_{f}"] = r.get(f, "")
            row[f"{tag}_notes"] = r.get("coder_notes", "")
        row.update({c: kept.get(a["gold_id"], {}).get(c, "") for c in FINAL})
        row["text"] = a.get("text", "")
        rows.append(row)
    return rows


def fmt(x: float | None, pct: bool = False) -> str:
    if x is None:
        return "n/a"
    return f"{x:.0%}" if pct else f"{x:.2f}"


def report(res: dict, n_rows: int, today: str = "") -> str:
    l1, l2 = res["labelled"]
    out = ["# Gold set: coder agreement", "",
           f"Rows: {n_rows}. Labelled by coder 1 (B): {l1}; coder 2 (C): {l2}; by both: {len(res['both'])}."
           + (f" Generated {today}." if today else ""), "",
           "| Label | Rows compared | Agree | % agreement | Cohen's kappa | Reading |", "|---|---|---|---|---|---|"]
    for f in FIELDS:
        s = res["stats"][f]
        name = f + (" (quadratic-weighted)" if f == "specificity" else "")
        out.append(f"| {name} | {s['n']} | {s['agree']} | {fmt(s['pct'], True)} | {fmt(s['kappa'])} | "
                   f"{band(s['kappa'])} |")
    out += ["", "Reading follows Landis & Koch (1977): 0.41-0.60 moderate, 0.61-0.80 substantial, "
            "above 0.80 almost perfect. Kappa removes the agreement two coders would reach by chance; "
            "it is n/a when a label has only one value in the rows compared.", ""]
    out += ["## Disagreements", "", f"{len(res['disagree'])} rows differ on category, framing or specificity - "
            "see `gold_disagreements.csv`. Discuss each, fill the `final_*` columns, then run "
            "`python src/part2_kappa.py --finalize`.", ""]
    if res["confusions"]:
        out += ["Most common category pairs (coder 1 -> coder 2):", ""]
        out += [f"- {x} -> {y}: {k}" for (x, y), k in res["confusions"].most_common(8)]
        out.append("")
    if res["framing_conf"]:
        out += ["Framing pairs (coder 1 -> coder 2):", ""]
        out += [f"- {x} -> {y}: {k}" for (x, y), k in res["framing_conf"].most_common()]
        out.append("")
    out += ["## Problems to fix in the sheets", ""]
    if not res["issues"] and not res["problems"]:
        out.append("None.")
    out += [f"- {i}" for i in res["issues"]]
    out += [f"- {who}, {gid}: {p}" for who, gid, p in res["problems"]]
    out.append("")
    return "\n".join(out)


# ------------------------------------------------------------------ step 2: finalize
def taxonomy_version(taxonomy: list[dict]) -> str:
    return (taxonomy[0].get("status") or "").strip() if taxonomy else ""


def finalize(c1: list[dict], c2: list[dict], resolved: list[dict], taxonomy: list[dict]) -> tuple[list[dict], list[str]]:
    """Final gold labels, or ([], reasons) when any row is missing, unresolved or invalid."""
    allowed = allowed_framing(taxonomy)
    pairs, errors = pair_rows(c1, c2)
    res_by = {r["gold_id"]: r for r in resolved}
    version = taxonomy_version(taxonomy)
    gold = []
    for a, b in pairs:
        gid = a["gold_id"]
        if not (is_labelled(a) and is_labelled(b)):
            errors.append(f"{gid}: not labelled by both coders")
            continue
        ca, cb = clean(a), clean(b)
        if ca == cb:
            quote = next((q for q in (a.get("evidence_quote"), b.get("evidence_quote"))
                          if quote_found(q or "", a.get("text", ""))), a.get("evidence_quote", ""))
            lab, how = {**ca, "evidence_quote": quote}, "agreed"
            notes = " | ".join(n for n in (a.get("coder_notes", ""), b.get("coder_notes", "")) if n.strip())
        else:
            r = res_by.get(gid, {})
            # A blank final_<field> keeps the coders' label when they agreed on that field;
            # a field they differ on must be filled.
            final = {f: (r.get(f"final_{f}") or "").strip() or (a[f] if ca[f] == cb[f] else "") for f in FIELDS}
            open_fields = [f for f in FIELDS if not final[f]]
            if open_fields:
                errors.append(f"{gid}: coders differ on {', '.join(open_fields)} and final_"
                              + "/final_".join(open_fields) + " is blank")
                continue
            quote = (r.get("final_evidence_quote") or "").strip() or next(
                (q for q in (a.get("evidence_quote"), b.get("evidence_quote")) if quote_found(q or "", a.get("text", ""))), "")
            lab = {**clean(final), "evidence_quote": quote}
            how, notes = "resolved", r.get("resolution_notes", "")
        bad = label_problems(lab["category"], lab["framing"], str(lab["specificity"]), lab["evidence_quote"],
                             a.get("text", ""), allowed)
        if bad:
            errors.append(f"{gid}: " + "; ".join(bad))
            continue
        gold.append({**{c: a.get(c, "") for c in META}, **lab, "quote_verified": "True", "resolution": how,
                     "rationale": notes, "taxonomy_version": version})
    return (gold, errors) if not errors else ([], errors)


# ------------------------------------------------------------------ CLI
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sheets", type=Path, default=PART2_OUT, help="folder with gold_coder1.csv / gold_coder2.csv")
    ap.add_argument("--taxonomy", type=Path, default=DATA / "taxonomy.csv")
    ap.add_argument("--gold", type=Path, default=ROOT / "eval" / "gold_labels.csv")
    ap.add_argument("--finalize", action="store_true", help="write eval/gold_labels.csv from agreed + resolved rows")
    args = ap.parse_args()

    p1, p2 = args.sheets / "gold_coder1.csv", args.sheets / "gold_coder2.csv"
    missing = [str(p) for p in (p1, p2) if not p.exists()]
    if missing:
        raise SystemExit("Missing coder sheet(s):\n  " + "\n  ".join(missing)
                         + "\nRun src/part2_gold_sample.py first.")
    c1, c2, taxonomy = read_csv(p1), read_csv(p2), read_csv(args.taxonomy)
    if not taxonomy:
        raise SystemExit(f"No categories in {args.taxonomy}.")
    dis_path = args.sheets / "gold_disagreements.csv"

    if args.finalize:
        gold, errors = finalize(c1, c2, read_csv(dis_path), taxonomy)
        if errors:
            print(f"Not written - {len(errors)} row(s) to fix first:")
            for e in errors[:40]:
                print("  " + e)
            if len(errors) > 40:
                print(f"  ... and {len(errors) - 40} more")
            raise SystemExit(1)
        write_csv(args.gold, gold, GOLD_COLS)
        how = Counter(g["resolution"] for g in gold)
        print(f"Wrote {args.gold}: {len(gold)} gold labels ({how['agreed']} agreed, {how['resolved']} resolved), "
              f"taxonomy {taxonomy_version(taxonomy) or '(no status)'}.")
        print("Categories: " + ", ".join(f"{c} {k}" for c, k in sorted(Counter(g['category'] for g in gold).items())))
        print("Framing:    " + ", ".join(f"{c} {k}" for c, k in sorted(Counter(g['framing'] for g in gold).items())))
        return

    res = compare(c1, c2, taxonomy)
    from datetime import date
    (args.sheets / "gold_agreement.md").write_text(report(res, len(c1), date.today().isoformat()), encoding="utf-8")
    rows = disagreement_rows(res["disagree"], read_csv(dis_path))
    write_csv(dis_path, rows, DISAGREE_COLS)

    l1, l2 = res["labelled"]
    print(f"Coverage: {len(c1)} rows | labelled by coder 1: {l1} | coder 2: {l2} | both: {len(res['both'])}")
    if not res["both"]:
        print("Nothing to compare yet - both coders must fill category, framing and specificity.")
    for f in FIELDS:
        s = res["stats"][f]
        print(f"  {f:<12} n={s['n']:<3} agree={fmt(s['pct'], True):<5} kappa={fmt(s['kappa'])} ({band(s['kappa'])})")
    kept = sum(1 for r in rows if any((r.get(c) or "").strip() for c in FINAL))
    print(f"Disagreements: {len(rows)} -> {dis_path}" + (f" ({kept} already resolved, kept)" if kept else ""))
    n_prob = len(res["issues"]) + len(res["problems"])
    if n_prob:
        print(f"Problems in the sheets: {n_prob} (listed in gold_agreement.md)")
    print(f"Report: {args.sheets / 'gold_agreement.md'}")


if __name__ == "__main__":
    main()
