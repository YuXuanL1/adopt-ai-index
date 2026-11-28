"""Offline tests for Person A's agent tools and loop (no network, no API key)."""
import csv
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from edgar import Filing, ciks, select_annual  # noqa: E402
from agent import tools as T  # noqa: E402
from agent import agent as A  # noqa: E402
from agent.stand_ins import classify_passage_standin, verify_quote_standin  # noqa: E402
import fake_sec  # noqa: E402


# ------------------------------------------------------------- Part 1: 10-K selection
def f(form, filed, period, acc):
    return Filing("0000019617", acc, form, filed, period, "d.htm", "")


def test_select_annual_one_original_per_year():
    fl = [f("10-K", "2022-02-20", "2021-12-31", "a1"), f("10-K/A", "2022-06-01", "2021-12-31", "a2"),
          f("10-K", "2023-02-20", "2022-12-31", "a3"), f("10-Q", "2023-05-01", "2023-03-31", "a4"),
          f("10-K", "2021-02-20", "2020-12-31", "a0")]
    got = select_annual(fl, 2021, 2025)
    assert {y: x.accession for y, x in got.items()} == {2021: "a1", 2022: "a3"}


def test_two_ciks():
    assert ciks("2012383;1364742") == ["2012383", "1364742"] and ciks("19617") == ["19617"]


# ------------------------------------------------------------- find_ai_passages
TEXT = ("Item 1. Business. We are a bank. We use machine learning models to detect fraud. "
        "We plan to expand generative AI tools next year. Our AIG exposure fell. "
        "Item 1A. Risk Factors. Rules on artificial intelligence could raise costs. Nothing else here.")


def test_one_passage_per_ai_sentence_and_exact_slices():
    ps = T.extract_passages(TEXT, "jpm", 2024, "acc")
    assert [p["focus_text"] for p in ps] == [
        "We use machine learning models to detect fraud.",
        "We plan to expand generative AI tools next year.",
        "Rules on artificial intelligence could raise costs."]
    for p in ps:                                   # exact slices -> quotes verify word for word
        assert TEXT[p["char_start"]:p["char_end"]] == p["text"]
        assert TEXT[p["focus_start"]:p["focus_end"]] == p["focus_text"]
    assert ps[0]["section"] == "Item 1 Business" and ps[2]["section"] == "Item 1A Risk Factors"
    assert [p["passage_id"] for p in ps] == ["jpm_FY2024_001", "jpm_FY2024_002", "jpm_FY2024_003"]


def test_aig_and_lowercase_ai_do_not_match():
    assert T.extract_passages("Our AIG exposure fell. We said it was fair. The aim is growth.", "x", 2024, "a") == []


# ------------------------------------------------------------- stand-ins
@pytest.mark.parametrize("sentence,section,expected", [
    ("We use machine learning models to detect fraud.", "Item 1 Business", "use"),
    ("We plan to expand our use of machine learning next year.", "Item 1 Business", "plan"),
    ("Rules on artificial intelligence could raise costs.", "Item 1A Risk Factors", "talk"),
    ("Technology spending included investments in artificial intelligence.", "Item 7 MD&A", "talk"),
])
def test_standin_framing(sentence, section, expected):
    lab = classify_passage_standin(sentence, "", context={"section": section, "focus_text": sentence})
    assert lab["framing"] == expected and lab["evidence_quote"] == sentence


def test_verify_quote_handles_spacing_and_hyphen_breaks():
    filing = "We deployed an  AI assis-\n tant to 200,000 employees “LLM Suite”."
    assert verify_quote_standin('We deployed an AI assistant to 200,000 employees "LLM Suite".', filing)
    assert not verify_quote_standin("We deployed an AI assistant to every employee in the Firm.", filing)


# ------------------------------------------------------------- the agent loop, end to end
@pytest.fixture
def sandbox(tmp_path, monkeypatch):
    """Point every output and cache path at a temp folder and seed fake 10-Ks."""
    import polite_http
    cache, out = tmp_path / "cache", tmp_path / "outputs"
    monkeypatch.setattr(polite_http, "CACHE", cache)
    monkeypatch.setattr(polite_http, "OUTPUTS", out)
    for name, val in {"TEXT_DIR": tmp_path / "text", "PASSAGE_DIR": tmp_path / "passages",
                      "AGENT_OUT": out / "agent", "PASSAGES_CSV": out / "agent" / "ai_passages.csv",
                      "OUTPUTS": out, "RAW_EDGAR": tmp_path / "raw"}.items():
        monkeypatch.setattr(T, name, val)
    monkeypatch.setattr(A, "AGENT_OUT", out / "agent")
    monkeypatch.setattr(A, "LABELS_CSV", out / "agent" / "agent_labels.csv")
    monkeypatch.setenv("EDGAR_USER_AGENT", "TestTeam AI-Index test@example.edu")
    fake_sec.seed(cache)
    return out


def test_scripted_agent_labels_every_passage(sandbox):
    s = A.run_agent("jpm", planner=A.ScriptedPlanner("jpm"), offline=True)
    assert s["filings"] == 5 and s["unlabeled"] == 0 and s["labelled"] == s["passages"] > 0
    rows = list(csv.DictReader(open(sandbox / "agent" / "agent_labels.csv")))
    assert list(rows[0]) == A.LABEL_FIELDS                      # the team's shared format
    assert all(r["quote_verified"] == "true" for r in rows)
    assert {r["framing"] for r in rows} == {"talk", "plan", "use"}
    trace = (Path(s["run_dir"]) / "trace.jsonl").read_text()
    assert '"tool": "verify_quote"' in trace and '"type": "finish"' in trace


def test_invented_quote_is_retried_then_flagged(sandbox, monkeypatch):
    calls = []

    def bad_classifier(text, codebook, retry=False, context=None):
        lab = classify_passage_standin(text, codebook, retry, context)
        if "LLM Suite" in context["focus_text"]:
            calls.append(retry)
            lab["evidence_quote"] = "We deployed LLM Suite to every employee of the Firm worldwide."  # invented
        return lab
    import agent.stand_ins as S
    monkeypatch.setattr(S, "load_tool_impls", lambda: {
        "get_codebook": (S.get_codebook_standin, "stand-in"), "classify_passage": (bad_classifier, "test"),
        "verify_quote": (S.verify_quote_standin, "stand-in"), "score_firm": (S.score_firm_standin, "stand-in")})
    monkeypatch.setattr(A, "load_tool_impls", S.load_tool_impls)
    A.run_agent("jpm", planner=A.ScriptedPlanner("jpm"), offline=True)
    rows = {r["passage_id"]: r for r in csv.DictReader(open(sandbox / "agent" / "agent_labels.csv"))}
    flagged = [r for r in rows.values() if "LLM Suite" in r["evidence_quote"]]
    assert flagged and all(r["quote_verified"] == "false" for r in flagged)
    assert True in calls and calls.count(True) == len(flagged)     # each retried exactly once


def test_guardrails_off_has_no_verify_tool_but_code_still_checks(sandbox):
    s = A.run_agent("jpm", planner=A.ScriptedPlanner("jpm"), offline=True, guardrails=False)
    trace = (Path(s["run_dir"]) / "trace.jsonl").read_text()
    assert '"tool": "verify_quote"' not in trace and '"tool": "get_codebook"' not in trace
    assert s["checked_by_code_not_agent"] == s["labelled"]
    rows = list(csv.DictReader(open(sandbox / "agent" / "agent_labels.csv")))
    assert {r["guardrails"] for r in rows} == {"off"}



def test_invalid_category_is_rejected_when_guardrails_on(sandbox, monkeypatch):
    import agent.stand_ins as S

    def bad(text, codebook, retry=False, context=None):
        lab = classify_passage_standin(text, codebook, retry, context)
        lab["category"] = "C99"                                  # not in the taxonomy
        return lab
    monkeypatch.setattr(A, "load_tool_impls", lambda: {
        "get_codebook": (S.get_codebook_standin, "stand-in"), "classify_passage": (bad, "test"),
        "verify_quote": (S.verify_quote_standin, "stand-in"), "score_firm": (S.score_firm_standin, "stand-in")})
    A.run_agent("jpm", planner=A.ScriptedPlanner("jpm"), offline=True)
    rows = list(csv.DictReader(open(sandbox / "agent" / "agent_labels.csv")))
    assert rows and all(r["quote_verified"] == "false" for r in rows)


def test_long_results_stay_valid_json_and_skip_nothing():
    import json
    many = {"accession": "x", "total_passages": 60, "offset": 0, "returned": 60, "next_offset": None,
            "by_section": {}, "passages": [{"passage_id": f"p{i:03d}", "section": "Item 1A Risk Factors",
                                            "matched_terms": "AI", "preview": "x" * 160} for i in range(60)]}
    text = A.fit_result(many, 6000)
    r = json.loads(text)                                   # must parse
    assert len(text) <= 6000 and 0 < r["returned"] < 60
    assert r["next_offset"] == r["returned"]               # the cut passages come in the next page
    labels = {"classifier": "x", "labelled": 40, "errors": [],
              "labels": [{"passage_id": f"p{i}", "quote": "y" * 120} for i in range(40)]}
    r = json.loads(A.fit_result(labels, 3000))
    assert r["labelled"] == 40 and len(r["labels"]) < 40 and "note" in r


def test_scripted_pages_through_many_passages(sandbox, monkeypatch):
    monkeypatch.setattr(A, "MAX_RESULT_CHARS", 1200)      # force several pages per filing
    s = A.run_agent("jpm", planner=A.ScriptedPlanner("jpm"), offline=True)
    assert s["unlabeled"] == 0 and s["labelled"] == s["passages"]


def test_model_outage_ends_run_cleanly_and_keeps_work(sandbox):
    class FlakyModel(A.ScriptedPlanner):
        model = "flaky"
        calls = 0

        def respond(self, system, tools, messages):
            FlakyModel.calls += 1
            if FlakyModel.calls == 14:                         # fail midway through labelling
                err = RuntimeError("overloaded")
                err.status_code = 503
                raise err
            return super().respond(system, tools, messages)
    s = A.run_agent("jpm", planner=FlakyModel("jpm"), offline=True)
    assert s["stop_reason"].startswith("model_error: RuntimeError 503 (the model is overloaded")
    assert 0 < s["labelled"] < s["passages"]                    # partial work kept, gaps reported
    rows = list(csv.DictReader(open(sandbox / "agent" / "agent_labels.csv")))
    assert len(rows) == s["labelled"]
