"""Tests for the PRIMARY index (Person C's Part 3 spec) - including the spec's handoff check 70.75 / 73.00."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

P4 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(P4 / "src"))
sys.path.insert(0, str(Path(__file__).parent))
import p4_from_agent as fa  # noqa: E402
from p4_client_index import build_client_index, calculate_index, compare_rankings  # noqa: E402
from test_part4_agent import fake_repo, lab  # noqa: E402

CFG = fa.load_config(fa.CONFIG_10K)
W = CFG["client_index"]["weights"]


def row(**k):
    return {"source_coverage_status": "complete", "evidence_count": 3, **k}


# ---------------------------------------------------------------- spec section 6 / 9 / 11
def test_spec_handoff_check_70_75_and_73_00():
    r = calculate_index(row(mention_density_score=60, breadth_score=80, specificity_score_normalized=75,
                            deployment_score=50, investment_score=100), W)
    assert r["client_informed_index"] == 70.75 and r["equal_weight_index"] == 73.00


def test_weights_sum_to_one_and_range_checked():
    assert sum(W.values()) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        calculate_index(row(mention_density_score=120, breadth_score=0, specificity_score_normalized=0,
                            deployment_score=0, investment_score=0), W)
    with pytest.raises(ValueError):
        calculate_index(row(), {**W, "deployment_score": 0.5})


def test_missing_source_is_nan_and_zero_evidence_is_zero():
    assert np.isnan(calculate_index({"source_coverage_status": "missing"}, W)["client_informed_index"])
    z = calculate_index({"source_coverage_status": "complete", "evidence_count": 0}, W)
    assert z["client_informed_index"] == 0 and z["equal_weight_index"] == 0


def test_investment_missing_reweight_vs_strict():
    base = row(mention_density_score=60, breadth_score=80, specificity_score_normalized=75, deployment_score=50,
               investment_score=np.nan)
    strict = calculate_index(base, W)
    assert np.isnan(strict["client_informed_index"])                       # spec's reference behaviour
    rw = calculate_index({**base, "_reweight_investment": True}, W)
    assert rw["client_informed_index"] == pytest.approx((.1 * 60 + .2 * 80 + .25 * 75 + .3 * 50) / .85, abs=0.01)
    assert rw["equal_weight_index"] == pytest.approx((60 + 80 + 75 + 50) / 4)
    assert "reweighted" in rw["weights_used"]
    other = calculate_index({**base, "breadth_score": np.nan, "_reweight_investment": True}, W)
    assert np.isnan(other["client_informed_index"])                          # only investment may be re-spread


# ---------------------------------------------------------------- evidence processing (C's final rules)
LABELS = [
    # aa FY2022: two C01 passages = two use cases (no use_case_id); 002b has no passage -> ignored
    lab("aa_FY2022_001", "C01", "use", 3), lab("aa_FY2022_002", "C01", "plan", 5), dict(lab("x", "C01", "use", 1), passage_id="aa_FY2022_002b"),
    # aa FY2023: C01 deployed (spec 4), C08 planned (spec 2), C00 false positive
    lab("aa_FY2023_001", "C01", "use", 4), lab("aa_FY2023_002", "C08", "plan", 2), lab("aa_FY2023_003", "C00", "talk", 1),
    # bb FY2021: C11 (AI strategy/capability) never counts, even as "use"
    lab("bb_FY2021_001", "C11", "use", 3), lab("bb_FY2022_001", "C12", "talk", 1),
    lab("bb_FY2023_001", "C06", "use", 5, verified=False),
]


def _build(tmp_path, labels, investments=None):
    root = fake_repo(tmp_path, labels)
    man = pd.read_csv(root / "outputs/part1/tenk_manifest.csv")
    man["n_sentences"] = 1000
    man.to_csv(root / "outputs/part1/tenk_manifest.csv", index=False)
    p, d, m, ev, names = fa.prepare(root, CFG, "on")
    firms = pd.DataFrame({"firm_id": ["aa", "bb"], "sectors": ["bank;retirement", "bank"]})
    return build_client_index(p, d, firms, CFG, investments)


@pytest.fixture()
def built(tmp_path):
    return _build(tmp_path, LABELS)


def get(built, firm, fy):
    x = built["index"]
    return x[(x.firm_id == firm) & (x.fiscal_year == fy)].iloc[0]


def test_each_passage_is_a_use_case_without_use_case_id(built):
    r = get(built, "aa", 2022)            # 001 (use, 3) and 002 (plan, 5), both C01
    assert r.evidence_count == 2 and r.n_use_cases == 2
    assert r.breadth_score == 10                                       # 1 category / 10
    assert r.specificity_score_normalized == 25 * ((3 + 5) / 2 - 1)
    assert r.deployment_score == 50                                    # 1 of 2 use cases is "use"
    assert r.mention_density_score == pytest.approx(100 * (1000 * 2 / 1000) / 10)
    assert "use cases = passages" in r.quality_flag


def test_use_case_id_groups_passages(tmp_path):
    labels = [dict(l, use_case_id="aa_fraud") if l["passage_id"].startswith("aa_FY2022") else l for l in LABELS]
    r = get(_build(tmp_path, labels), "aa", 2022)
    assert r.n_use_cases == 1
    assert r.specificity_score_normalized == 25 * (5 - 1)              # strongest documented detail
    assert r.deployment_score == 100                                   # "use" if any passage says use


def test_risk_strategy_and_false_positives_excluded(built):
    r = get(built, "aa", 2023)
    assert r.evidence_count == 2 and r.breadth_score == 20              # C01 + C08; C00 excluded
    assert r.specificity_score_normalized == pytest.approx(25 * ((4 + 2) / 2 - 1))
    assert r.deployment_score == 50                                     # plan counts 0
    assert r.all_ai_sentences == 3 and r.consistency_score == 100.0     # C01 continued from FY2022
    b = get(built, "bb", 2021)                                          # C11 "use" does not count
    assert b.evidence_count == 0 and b.client_informed_index == 0


def test_zero_evidence_complete_vs_provisional(built):
    r = get(built, "aa", 2021)                                          # no AI sentences at all
    assert r.source_coverage_status == "complete" and r.client_informed_index == 0
    assert "not verified absence" in r.quality_flag
    b = get(built, "bb", 2022)                                          # only C12 risk talk -> 0 evidence
    assert b.evidence_count == 0 and b.client_informed_index == 0 and np.isnan(b.consistency_score)
    u = get(built, "bb", 2023)                                          # quote failed -> label dropped
    assert u.source_coverage_status == "provisional" and not u.headline_eligible


def test_investment_annotations_c_format(tmp_path):
    inv = pd.DataFrame([{"firm_id": "aa", "period": "FY2023", "investment_stage": "documented", "evidence_id": "aa_FY2023_001"},
                        {"firm_id": "aa", "period": "FY2022", "investment_stage": "announced", "evidence_id": ""},
                        {"firm_id": "bb", "period": "2022Q4", "investment_stage": "none", "evidence_id": ""}])
    b = _build(tmp_path, LABELS, inv)
    r = get(b, "aa", 2023)
    assert r.investment_score == 100 and r.weights_used == "spec"
    assert r.client_informed_index == pytest.approx(.3 * 50 + .25 * 50 + .2 * 20 + .15 * 100 + .1 * 20, abs=.01)
    a22 = get(b, "aa", 2022)                                            # announced without evidence -> missing
    assert np.isnan(a22.investment_score) and "evidence_id missing" in a22.quality_flag
    assert get(b, "bb", 2022).investment_score == 0                     # 'none' + complete coverage -> 0
    assert np.isnan(get(b, "aa", 2021).investment_score)                # no annotation -> missing, not 0


def test_components_match_part3_calculate_metrics(built):
    """Same evidence through C's src/part3_calculate_metrics.metric_rows -> same component scores."""
    repo = P4.parent
    if not (repo / "src" / "part3_calculate_metrics.py").exists():
        pytest.skip("Person C's part3_calculate_metrics.py is not in this checkout")
    sys.path.insert(0, str(repo))
    from src.part3_calculate_metrics import metric_rows
    p = built["passages"]
    p = p[p["_labelled"]]
    passages = [{"passage_id": r.passage_id, "firm_id": r.firm_id, "quarter": f"FY{r.fiscal_year}", "dup_of": "",
                 "text": "q"} for r in p.itertuples()]
    classes = [{"passage_id": r.passage_id, "status": "classified", "category": r.category, "framing": r.framing,
                "specificity": str(int(r.specificity)), "evidence_quote": "q"} for r in p.itertuples()]
    taxonomy = pd.read_csv(repo / "data" / "taxonomy.csv").to_dict("records")
    idx = built["index"]
    coverage = [{"firm_id": r.firm_id, "period": r.quarter, "coverage_status": "complete",
                 "total_document_sentences": str(r.total_sentences), "qualified_ai_sentences": str(r.evidence_count)}
                for r in idx.itertuples()]
    rows, _ = metric_rows(passages, classes, taxonomy, coverage)
    c = {(r["firm_id"], r["period"]): r for r in rows}
    checked = 0
    for r in idx[idx.evidence_count > 0].itertuples():
        m = c[(r.firm_id, r.quarter)]
        assert r.breadth_score == pytest.approx(m["category_breadth_score"])
        assert r.specificity_score_normalized == pytest.approx(m["specificity_score_0_to_100"])
        assert r.deployment_score == pytest.approx(m["actual_deployment_score_0_to_100"])
        assert r.mention_density_score == pytest.approx(m["mention_density_score_0_to_100"])
        checked += 1
    assert checked >= 2


def test_rank_comparison_runs():
    x = pd.DataFrame({"firm_id": list("abcd") * 2, "fiscal_year": [2024] * 4 + [2025] * 4,
                      "client_informed_index": [10, 20, 30, 40, 5, 15, 25, 35]})
    r = compare_rankings(x, pd.Series([1, 2, 3, 4, 4, 3, 2, 1]), "test")
    assert r["years_compared"] == 2 and r["mean_spearman"] == pytest.approx(0.0)
