"""Part 3: aggregate classified AI passages into firm-period metrics.

Run from repository root:
    python src/part3_calculate_metrics.py

Inputs:
    outputs/part2/ai_passages.csv
    outputs/part3/ai_classifications.csv
    data/taxonomy.csv
Optional:
    outputs/part3/document_coverage.csv (document denominators / coverage)
    outputs/part3/investment_annotations.csv (separately verified investments)

Outputs:
    outputs/part3/firm_period_metrics.csv
    outputs/part3/metric_quality_issues.csv

IMPORTANT: This file does not calculate a weighted AI Adoption Index (Part 4).
No missing values are silently converted into measured zeros. Period labels are retained
exactly as supplied, including FY2021; an annual label is never called a quarter.
"""
from __future__ import annotations

import argparse
import csv
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

METRIC_FIELDS = [
    "firm_id", "period", "period_type", "source_coverage_status", "classification_status",
    "n_source_passages", "n_classified", "n_eligible_passages", "n_distinct_use_cases",
    "use_case_dedup_status", "n_adoption_categories", "taxonomy_category_denominator",
    "category_breadth_score", "specificity_mean_1_to_5", "specificity_score_0_to_100",
    "n_use", "n_plan", "n_talk", "actual_deployment_score_0_to_100",
    "deployment_interpretation", "qualified_ai_sentences", "total_document_sentences",
    "mention_density_per_1000", "mention_density_score_0_to_100", "investment_stage",
    "investment_score_0_to_100", "core_metrics_complete", "quality_flags",
]
ISSUE_FIELDS = ["firm_id", "period", "passage_id", "issue", "detail"]
ADOPTION_CATEGORIES = {f"C{i:02d}" for i in range(1, 11)}
VALID_FRAMING = {"talk", "plan", "use"}
INVESTMENT_STAGES = {"none": 0.0, "announced": 50.0, "documented": 100.0, "unknown": None}


def read_csv(path: Path, required: set[str] | None = None, optional: bool = False) -> list[dict[str, str]]:
    if not path.exists():
        if optional:
            return []
        raise FileNotFoundError(f"Missing input file: {path}")
    with path.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = (required or set()) - set(reader.fieldnames or [])
        if missing:
            raise ValueError(f"{path}: missing columns {sorted(missing)}")
        return list(reader)


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def number(value: object) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def period_type(period: str) -> str:
    if re.fullmatch(r"\d{4}Q[1-4]", period):
        return "quarter_label_unverified"
    if re.fullmatch(r"FY\d{4}|\d{4}-annual", period, re.I):
        return "annual"
    return "unverified"


def checked_taxonomy(rows: list[dict]) -> tuple[dict[str, set[str]], set[str]]:
    allowed: dict[str, set[str]] = {}
    for r in rows:
        cat = r.get("category_id", "").strip()
        frames = {f.strip().lower() for f in r.get("allowed_framing", "").split(";") if f.strip()}
        if not cat or cat in allowed or not frames or not frames <= VALID_FRAMING:
            raise ValueError(f"Invalid taxonomy row for {cat!r}")
        allowed[cat] = frames
    if not ADOPTION_CATEGORIES <= allowed.keys():
        raise ValueError("Taxonomy lacks one or more core business use categories C01-C10")
    if allowed.get("C00") != {"talk"} or allowed.get("C12") != {"talk"}:
        raise ValueError("C00 and C12 must have allowed_framing=talk")
    return allowed, ADOPTION_CATEGORIES


def group_by_period(rows: list[dict], key: str = "quarter") -> dict[tuple[str, str], list[dict]]:
    output: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for row in rows:
        firm, period = row.get("firm_id", "").strip(), row.get(key, "").strip()
        if not firm or not period:
            raise ValueError(f"Input record missing firm_id or {key}: {row!r}")
        output[(firm, period)].append(row)
    return output


def merge_evidence(passages: list[dict], classifications: list[dict], allowed: dict[str, set[str]]) -> tuple[dict, list[dict]]:
    """Join by passage_id and produce explicit issues instead of silently using bad rows."""
    issues: list[dict] = []
    by_id: dict[str, dict] = {}
    for p in passages:
        pid = p.get("passage_id", "").strip()
        if not pid:
            raise ValueError("Missing passage_id in passage source")
        if pid in by_id:
            raise ValueError(f"Duplicate passage_id in extraction file: {pid}")
        by_id[pid] = p
    classes: dict[str, dict] = {}
    for c in classifications:
        pid = c.get("passage_id", "").strip()
        if not pid or pid in classes:
            raise ValueError(f"Duplicate/empty passage_id in classification CSV: {pid!r}")
        classes[pid] = c

    evidence: dict[tuple[str, str], list[dict]] = defaultdict(list)
    scope: dict[tuple[str, str], dict] = defaultdict(lambda: {"n_source": 0, "n_classified": 0, "n_skipped_duplicate": 0})
    for pid, p in by_id.items():
        firm, period = p.get("firm_id", "").strip(), p.get("quarter", "").strip()
        if not firm or not period:
            issues.append({"firm_id": firm, "period": period, "passage_id": pid, "issue": "missing_metadata", "detail": "Missing firm_id or quarter"})
            continue
        key = (firm, period)
        if p.get("dup_of", "").strip():
            scope[key]["n_skipped_duplicate"] += 1
            continue
        scope[key]["n_source"] += 1
        c = classes.get(pid)
        if not c or c.get("status", "").strip().lower() != "classified":
            issues.append({"firm_id": firm, "period": period, "passage_id": pid, "issue": "unclassified", "detail": (c or {}).get("error", "Missing classification")})
            continue
        cat, framing = c.get("category", "").strip(), c.get("framing", "").strip().lower()
        score = number(c.get("specificity"))
        if cat not in allowed or framing not in allowed[cat] or score is None or score != int(score) or not 1 <= score <= 5 or (cat == "C00" and score != 1):
            issues.append({"firm_id": firm, "period": period, "passage_id": pid, "issue": "invalid_label", "detail": f"{cat}/{framing}/{c.get('specificity')}"})
            continue
        quote = c.get("evidence_quote", "") or ""
        original = p.get("text", "") or ""
        if not quote.strip() or quote not in original:
            issues.append({"firm_id": firm, "period": period, "passage_id": pid, "issue": "invalid_quote", "detail": "Quote absent from source passage"})
            continue
        scope[key]["n_classified"] += 1
        evidence[key].append({"passage_id": pid, "category": cat, "framing": framing,
                              "specificity": int(score), "use_case_id": (c.get("use_case_id") or p.get("use_case_id") or "").strip()})
    for pid in classes.keys() - by_id.keys():
        issues.append({"firm_id": "", "period": "", "passage_id": pid, "issue": "orphan_classification", "detail": "Not found in extraction file"})
    return {"evidence": evidence, "scope": scope}, issues


def lookup_optional(rows: list[dict], name: str, issues: list[dict]) -> dict[tuple[str, str], dict]:
    result = {}
    for r in rows:
        period = (r.get("period") or r.get("quarter") or "").strip()
        key = (r.get("firm_id", "").strip(), period)
        if not all(key):
            issues.append({"firm_id": key[0], "period": key[1], "passage_id": "", "issue": f"invalid_{name}", "detail": "Missing firm_id or period"})
            continue
        if key in result:
            raise ValueError(f"Duplicate {name} record for {key}")
        result[key] = r
    return result


def metric_rows(passages: list[dict], classifications: list[dict], taxonomy: list[dict],
                coverage: list[dict] | None = None, investments: list[dict] | None = None,
                density_reference: float = 10.0) -> tuple[list[dict], list[dict]]:
    if density_reference <= 0:
        raise ValueError("density_reference must be > 0")
    allowed, categories = checked_taxonomy(taxonomy)
    joined, issues = merge_evidence(passages, classifications, allowed)
    cov = lookup_optional(coverage or [], "coverage", issues)
    inv = lookup_optional(investments or [], "investment", issues)
    all_keys = sorted(joined["scope"].keys() | cov.keys() | inv.keys())
    metrics: list[dict] = []
    for key in all_keys:
        firm, period = key
        scope = joined["scope"].get(key, {"n_source": 0, "n_classified": 0})
        evidence = joined["evidence"].get(key, [])
        flags = []
        all_classified = scope["n_source"] == scope["n_classified"]
        if not all_classified:
            flags.append("unclassified_or_invalid_passages")
        eligible = [r for r in evidence if r["category"] in categories and r["framing"] in {"plan", "use"}]
        # Without externally curated stable use_case_id, a passage is a provisional proxy;
        # do not pretend these are unique real-world applications.
        has_ids = bool(eligible) and all(r["use_case_id"] for r in eligible)
        if eligible and not has_ids:
            flags.append("use_case_ids_missing_passage_level_proxy")
        units: dict[str, list[dict]] = defaultdict(list)
        for r in eligible:
            uid = r["use_case_id"] if has_ids else r["passage_id"]
            units[uid].append(r)
        # Different categories for the same use_case_id are ambiguous: reject automatic collapse.
        for uid, group in units.items():
            if len({r["category"] for r in group}) > 1:
                flags.append("conflicting_categories_for_use_case_id")
                issues.append({"firm_id": firm, "period": period, "passage_id": uid,
                               "issue": "use_case_category_conflict", "detail": ";".join(sorted({r["category"] for r in group}))})
        valid_units = all(len({r["category"] for r in group}) == 1 for group in units.values())
        summary = []
        if valid_units:
            for group in units.values():
                # Max evidence stage: use > plan; specificity = strongest documented detail.
                summary.append({"category": group[0]["category"],
                                "framing": "use" if any(r["framing"] == "use" for r in group) else "plan",
                                "specificity": max(r["specificity"] for r in group)})
        n_use = sum(r["framing"] == "use" for r in summary)
        n_plan = sum(r["framing"] == "plan" for r in summary)
        n_talk = sum(r["framing"] == "talk" for r in evidence)
        n_categories = len({r["category"] for r in summary})
        breadth = 100.0 * n_categories / len(categories) if all_classified and valid_units else None
        mean_spec = (sum(r["specificity"] for r in summary) / len(summary)) if summary else None
        specificity = 25 * (mean_spec - 1) if mean_spec is not None and all_classified and valid_units else None
        deployment = 100.0 * n_use / len(summary) if summary and all_classified and valid_units else None
        if not summary:
            flags.append("no_qualifying_business_use_evidence")
        if summary and not has_ids:
            flags.append("deployment_and_specificity_provisional")
        coverage_row = cov.get(key)
        status = (coverage_row or {}).get("coverage_status", "missing").strip().lower() or "missing"
        total = number((coverage_row or {}).get("total_document_sentences"))
        qualified = number((coverage_row or {}).get("qualified_ai_sentences"))
        density_raw = density_score = None
        if status == "complete" and total is not None and qualified is not None and total > 0 and 0 <= qualified <= total:
            density_raw = qualified / total * 1000.0
            density_score = 100.0 * min(1.0, density_raw / density_reference)
        else:
            flags.append("mention_density_unavailable_incomplete_document_coverage")
        investment_row = inv.get(key)
        stage = (investment_row or {}).get("investment_stage", "unknown").strip().lower() or "unknown"
        if stage not in INVESTMENT_STAGES:
            flags.append("invalid_investment_stage")
            stage = "unknown"
        # A manual 'none' is admissible only when coverage is complete.
        investment = INVESTMENT_STAGES[stage] if stage != "none" or status == "complete" else None
        if investment is None:
            flags.append("investment_not_verified")
        if investment_row and stage in {"announced", "documented"} and not (investment_row.get("evidence_id") or "").strip():
            investment = None
            flags.append("investment_evidence_id_missing")
        if status != "complete":
            flags.append("coverage_not_verified")
        if period_type(period) != "annual" and period_type(period) != "quarter_label_unverified":
            flags.append("period_format_unverified")
        metrics.append({
            "firm_id": firm, "period": period, "period_type": period_type(period),
            "source_coverage_status": status,
            "classification_status": "complete" if all_classified else "incomplete",
            "n_source_passages": scope["n_source"], "n_classified": scope["n_classified"],
            "n_eligible_passages": len(eligible), "n_distinct_use_cases": len(summary) if valid_units and has_ids else "",
            "use_case_dedup_status": "stable_ids" if has_ids else ("passage_proxy" if eligible else "no_evidence"),
            "n_adoption_categories": n_categories if valid_units else "",
            "taxonomy_category_denominator": len(categories),
            "category_breadth_score": breadth,
            "specificity_mean_1_to_5": mean_spec if all_classified and valid_units else None,
            "specificity_score_0_to_100": specificity,
            "n_use": n_use, "n_plan": n_plan, "n_talk": n_talk,
            "actual_deployment_score_0_to_100": deployment,
            "deployment_interpretation": "share_of_qualifying_use_cases_claimed_operational;not_pilot_maturity",
            "qualified_ai_sentences": qualified if qualified is not None else "",
            "total_document_sentences": total if total is not None else "",
            "mention_density_per_1000": density_raw,
            "mention_density_score_0_to_100": density_score,
            "investment_stage": stage,
            "investment_score_0_to_100": investment,
            "core_metrics_complete": str(all(v is not None for v in (breadth, specificity, deployment, density_score, investment))).lower(),
            "quality_flags": ";".join(sorted(set(flags))),
        })
    return metrics, issues


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--passages", type=Path, default=ROOT / "outputs/part2/ai_passages.csv")
    ap.add_argument("--classifications", type=Path, default=ROOT / "outputs/part3/ai_classifications.csv")
    ap.add_argument("--taxonomy", type=Path, default=ROOT / "data/taxonomy.csv")
    ap.add_argument("--coverage", type=Path, default=ROOT / "outputs/part3/document_coverage.csv")
    ap.add_argument("--investments", type=Path, default=ROOT / "outputs/part3/investment_annotations.csv")
    ap.add_argument("--output", type=Path, default=ROOT / "outputs/part3/firm_period_metrics.csv")
    ap.add_argument("--issues", type=Path, default=ROOT / "outputs/part3/metric_quality_issues.csv")
    ap.add_argument("--density-reference", type=float, default=10.0)
    args = ap.parse_args()
    passages = read_csv(args.passages, {"passage_id", "firm_id", "quarter", "dup_of", "text"})
    classes = read_csv(args.classifications, {"passage_id", "status", "category", "framing", "specificity", "evidence_quote"})
    taxonomy = read_csv(args.taxonomy, {"category_id", "allowed_framing"})
    coverage = read_csv(args.coverage, {"firm_id", "period", "coverage_status", "total_document_sentences", "qualified_ai_sentences"}, optional=True)
    investments = read_csv(args.investments, {"firm_id", "period", "investment_stage", "evidence_id"}, optional=True)
    metrics, issues = metric_rows(passages, classes, taxonomy, coverage, investments, args.density_reference)
    write_csv(args.output, METRIC_FIELDS, metrics)
    write_csv(args.issues, ISSUE_FIELDS, issues)
    print(f"Wrote {len(metrics)} firm-period rows: {args.output}")
    print(f"Quality issues: {len(issues)} -> {args.issues}")
    print(f"All five core metrics available: {sum(r['core_metrics_complete'] == 'true' for r in metrics)}/{len(metrics)}")
    if not coverage:
        print("NOTE: no document_coverage.csv: density and corpus coverage remain missing.")
    if not investments:
        print("NOTE: no investment_annotations.csv: investment remains unknown, not zero.")
    print("NOTE: this is Part 3 metric aggregation, NOT the Part 4 weighted composite index.")


if __name__ == "__main__":
    main()
