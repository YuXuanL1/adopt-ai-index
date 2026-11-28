"""Offline tests for Part 3 aggregation; no Gemini calls or financial filings needed."""
from __future__ import annotations
import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "src" / "part3_calculate_metrics.py"
spec = importlib.util.spec_from_file_location("part3_calculate_metrics", SCRIPT)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def taxonomy():
    return [{"category_id": f"C{i:02d}", "allowed_framing": "talk;plan;use"}
            for i in range(1, 12)] + [
                {"category_id": "C12", "allowed_framing": "talk"},
                {"category_id": "C00", "allowed_framing": "talk"},
            ]


def pair(pid, cat, frame, spec, *, quarter="FY2023", firm="bac", use_case_id=""):
    quote = f"Proof for {pid}."
    p = {"passage_id": pid, "firm_id": firm, "quarter": quarter, "dup_of": "", "text": quote, "use_case_id": use_case_id}
    c = {"passage_id": pid, "status": "classified", "category": cat, "framing": frame,
         "specificity": str(spec), "evidence_quote": quote, "use_case_id": use_case_id}
    return p, c


def test_aggregates_three_valid_business_uses_and_ignores_risk():
    cases = [pair("a", "C01", "use", 5, use_case_id="fraud"),
             pair("b", "C01", "plan", 2, use_case_id="fraud"),
             pair("c", "C03", "plan", 3, use_case_id="risk"),
             pair("d", "C12", "talk", 1)]
    p, c = zip(*cases)
    rows, issues = m.metric_rows(list(p), list(c), taxonomy(),
        [{"firm_id": "bac", "period": "FY2023", "coverage_status": "complete",
          "qualified_ai_sentences": "5", "total_document_sentences": "1000"}],
        [{"firm_id": "bac", "period": "FY2023", "investment_stage": "documented", "evidence_id": "doc-1"}])
    r = rows[0]
    assert not issues
    assert r["period_type"] == "annual"
    assert r["n_distinct_use_cases"] == 2
    assert r["n_use"] == 1 and r["n_plan"] == 1 and r["n_talk"] == 1
    assert r["category_breadth_score"] == pytest.approx(20)
    assert r["specificity_mean_1_to_5"] == pytest.approx(4)
    assert r["specificity_score_0_to_100"] == pytest.approx(75)
    assert r["actual_deployment_score_0_to_100"] == pytest.approx(50)
    assert r["mention_density_per_1000"] == pytest.approx(5)
    assert r["mention_density_score_0_to_100"] == pytest.approx(50)
    assert r["investment_score_0_to_100"] == 100
    assert r["core_metrics_complete"] == "true"


def test_missing_coverage_and_investment_are_unknown_not_zero():
    p, c = pair("a", "C11", "plan", 2)
    rows, issues = m.metric_rows([p], [c], taxonomy())
    r = rows[0]
    assert r["category_breadth_score"] == 0
    assert r["specificity_score_0_to_100"] is None
    assert r["actual_deployment_score_0_to_100"] is None
    assert r["mention_density_score_0_to_100"] is None
    assert r["investment_score_0_to_100"] is None
    assert r["core_metrics_complete"] == "false"


def test_incomplete_classification_never_looks_like_complete_metric():
    p, c = pair("a", "C01", "use", 4)
    c["status"] = "needs_review"
    rows, issues = m.metric_rows([p], [c], taxonomy())
    assert rows[0]["classification_status"] == "incomplete"
    assert rows[0]["category_breadth_score"] is None
    assert any(i["issue"] == "unclassified" for i in issues)


def test_c12_use_is_rejected_not_silently_reassigned():
    p, c = pair("a", "C12", "use", 3)
    rows, issues = m.metric_rows([p], [c], taxonomy())
    assert rows[0]["n_classified"] == 0
    assert issues[0]["issue"] == "invalid_label"


def test_duplicate_extraction_passages_not_counted():
    p, c = pair("a", "C01", "use", 3)
    p2, _ = pair("b", "C01", "use", 3)
    p2["dup_of"] = "a"
    rows, issues = m.metric_rows([p, p2], [c], taxonomy())
    assert rows[0]["n_source_passages"] == 1
    assert rows[0]["n_eligible_passages"] == 1
    assert rows[0]["use_case_dedup_status"] == "passage_proxy"
    assert not issues


def test_investment_requires_citation_and_none_requires_coverage():
    p, c = pair("a", "C01", "use", 3)
    rr, _ = m.metric_rows([p], [c], taxonomy(),
        investments=[{"firm_id": "bac", "period": "FY2023", "investment_stage": "documented", "evidence_id": ""}])
    assert rr[0]["investment_score_0_to_100"] is None
    rr, _ = m.metric_rows([p], [c], taxonomy(),
        investments=[{"firm_id": "bac", "period": "FY2023", "investment_stage": "none", "evidence_id": ""}])
    assert rr[0]["investment_score_0_to_100"] is None


def test_period_labels_are_not_rewritten():
    p, c = pair("a", "C01", "use", 3, quarter="2024Q4")
    rr, _ = m.metric_rows([p], [c], taxonomy())
    assert rr[0]["period"] == "2024Q4"
    assert rr[0]["period_type"] == "quarter_label_unverified"


def test_rejects_invalid_taxonomy_and_empty_denominators():
    p, c = pair("a", "C01", "use", 3)
    with pytest.raises(ValueError):
        m.metric_rows([p], [c], taxonomy()[:-1])
    with pytest.raises(ValueError):
        m.metric_rows([p], [c], taxonomy(), density_reference=0)


def test_csv_utf8_bom_input(tmp_path):
    out = tmp_path / "s.csv"
    out.write_text("\ufefffirm_id,quarter\nbac,FY2023\n", encoding="utf8")
    rows = m.read_csv(out, {"firm_id", "quarter"})
    assert rows == [{"firm_id": "bac", "quarter": "FY2023"}]
