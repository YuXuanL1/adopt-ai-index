"""Tests for the TP3 (10-K, agent-label) path: framing metrics, zero rule, unverified labels, score_firm."""
import sys
from pathlib import Path

import pandas as pd
import pytest

P4 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(P4 / "src"))
sys.path.insert(0, str(P4.parent))
import p4_from_agent as fa  # noqa: E402


def fake_repo(tmp: Path, labels: list[dict]) -> Path:
    """Two firms x FY2021-2023 10-Ks, cached text so density uses real lengths."""
    (tmp / "outputs/part1").mkdir(parents=True)
    (tmp / "outputs/agent").mkdir(parents=True)
    (tmp / "data/text").mkdir(parents=True)
    man, pas = [], []
    for firm in ["aa", "bb"]:
        for fy in [2021, 2022, 2023]:
            acc = f"{firm}-{fy}"
            (tmp / "data/text" / f"{acc}.txt").write_text("x" * 100_000)
            man.append({"firm_id": firm, "firm_name": firm.upper(), "cik": 1, "fiscal_year": fy, "form": "10-K",
                        "filing_date": f"{fy + 1}-02-15", "report_date": f"{fy}-12-31", "accession": acc,
                        "primary_doc": f"{acc}.htm", "local_path": "", "doc_url": "", "index_url": "", "status": "ok"})
    # aa: no AI in 2021, 2 sentences in 2022, 3 in 2023; bb: 1 sentence every year
    for pid, firm, fy in [("aa_FY2022_001", "aa", 2022), ("aa_FY2022_002", "aa", 2022), ("aa_FY2023_001", "aa", 2023),
                          ("aa_FY2023_002", "aa", 2023), ("aa_FY2023_003", "aa", 2023),
                          ("bb_FY2021_001", "bb", 2021), ("bb_FY2022_001", "bb", 2022), ("bb_FY2023_001", "bb", 2023)]:
        pas.append({"passage_id": pid, "firm_id": firm, "fiscal_year": fy, "accession": f"{firm}-{fy}",
                    "section": "Item 1", "char_start": 0, "char_end": 10, "focus_start": 0, "focus_end": 10,
                    "matched_terms": "AI", "focus_text": f"sentence {pid}", "text": f"sentence {pid}"})
    pd.DataFrame(man).to_csv(tmp / "outputs/part1/tenk_manifest.csv", index=False)
    pd.DataFrame(pas).to_csv(tmp / "outputs/agent/ai_passages.csv", index=False)
    pd.DataFrame(labels).to_csv(tmp / "outputs/agent/agent_labels.csv", index=False)
    return tmp


def lab(pid, cat, framing, spec, verified=True, g="on"):
    return {"passage_id": pid, "category": cat, "framing": framing, "specificity": spec, "evidence_quote": "q",
            "quote_verified": verified, "rationale": "", "model": "claude-test", "guardrails": g}


LABELS = [lab("aa_FY2022_001", "C01", "use", 3), lab("aa_FY2022_002", "C12", "talk", 1),
          lab("aa_FY2023_001", "C01", "use", 4), lab("aa_FY2023_002", "C08", "plan", 2),
          lab("aa_FY2023_003", "C00", "talk", 1),                       # false positive
          lab("bb_FY2021_001", "C12", "talk", 1), lab("bb_FY2022_001", "C12", "talk", 1),
          lab("bb_FY2023_001", "C06", "use", 5, verified=False),        # quote failed -> label dropped
          lab("aa_FY2022_001", "C05", "talk", 1, g="off")]              # guardrails-off row ignored


@pytest.fixture()
def metrics(tmp_path):
    root = fake_repo(tmp_path, LABELS)
    cfg = fa.load_config(fa.CONFIG_10K)
    p, d, m, ev, names = fa.prepare(root, cfg, "on")
    return m.set_index(["firm_id", "fiscal_year"])


def test_one_row_per_fiscal_year_including_no_ai_years(metrics):
    assert sorted(metrics.index) == [(f, y) for f in ["aa", "bb"] for y in [2021, 2022, 2023]]


def test_framing_metrics(metrics):
    r = metrics.loc[("aa", 2023)]
    assert r.n_use == 1 and r.n_plan == 1 and r.n_context == 1
    assert r.use_share == pytest.approx(1 / 2)           # C00 excluded from the denominator
    assert r.deployed_share == pytest.approx(1 / 2)      # use / (use + plan)
    assert r.specificity == 4 and r.use_breadth == 1
    assert r.persistence == 1.0                          # C01 used in 2022 and 2023
    assert r["density_10-K"] == pytest.approx(2.0)       # 2 non-C00 sentences per 100k chars


def test_zero_rule_for_years_without_ai(metrics):
    r = metrics.loc[("aa", 2021)]
    assert r.n_passages == 0 and r["density_10-K"] == 0
    assert r.use_share == 0 and r.specificity == 0 and r.use_breadth == 0


def test_unverified_label_is_dropped(metrics):
    r = metrics.loc[("bb", 2023)]
    assert r.n_unverified_dropped == 1 and r.n_use == 0
    assert pd.isna(r.use_share)        # its only passage lost its label -> not "complete" -> missing, not 0


def test_score_firm_returns_client_index_per_year(tmp_path, monkeypatch):
    root = fake_repo(tmp_path, LABELS)
    man = pd.read_csv(root / "outputs/part1/tenk_manifest.csv")
    man["n_sentences"] = 1000
    man.to_csv(root / "outputs/part1/tenk_manifest.csv", index=False)
    import p4_agent_inputs
    real = p4_agent_inputs.load_agent_outputs
    monkeypatch.setattr(fa, "load_agent_outputs", lambda r, g="on", l=None: real(root, g, l))
    import part4
    out = part4.score_firm("aa", str(root / "outputs/agent/agent_labels.csv"))
    assert set(out["by_fiscal_year"]) == {"2021", "2022", "2023"}
    y = out["by_fiscal_year"]["2023"]
    assert y["status"] == "complete" and y["evidence_count"] == 2          # C01 use + C08 plan; C00 excluded
    assert 0 <= y["client_informed_index"] <= 100
    assert set(y["scores_0_100"]) == {"deployment", "specificity", "breadth", "investment", "mention_density"}
    assert "peer_relative_z_index" in y
    assert out["by_fiscal_year"]["2021"]["client_informed_index"] == 0   # no AI sentences, complete 10-K
    assert not any("STAND-IN" in n for n in out["notes"])


def test_stand_in_labels_never_freeze_a_baseline(tmp_path):
    stand = [dict(l, category="UNCATEGORIZED", model="classifier: stand-in keyword rules v0") for l in LABELS]
    root = fake_repo(tmp_path, stand)
    out = tmp_path / "out"
    fa.run(root, out)
    assert (out / "STAND_IN_LABELS_NOT_RESULTS.txt").exists()
    first = (out / "baseline_params.json").read_text()
    pd.DataFrame(LABELS).to_csv(root / "outputs/agent/agent_labels.csv", index=False)   # real labels arrive
    fa.run(root, out)
    assert not (out / "STAND_IN_LABELS_NOT_RESULTS.txt").exists()
    assert (out / "baseline_params.json").read_text() != first                          # re-fitted, then frozen
