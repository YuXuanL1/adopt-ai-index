"""Person C's real classifier (src/part3_*.py) running inside the agent, with a fake model.

No API key or network: agent.classify._create is replaced by a function that reads the
passage out of C's prompt and answers like the model would.
"""
import csv
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_agent import sandbox  # noqa: E402,F401  (fixture)
from agent import agent as A  # noqa: E402

pytestmark = pytest.mark.real_classifier


def _passage_from(prompt: str) -> str:
    tail = prompt[prompt.rindex("PASSAGE:\n") + len("PASSAGE:\n"):]
    return json.JSONDecoder().raw_decode(tail)[0]


def _reply(obj) -> SimpleNamespace:
    content = obj if isinstance(obj, str) else json.dumps(obj)
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.fixture
def fake_model(monkeypatch):
    """Install a fake model; `answer(passage, prompt, n)` decides each reply."""
    import agent.classify as C
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setenv("AGENT_PROVIDER", "gemini")
    C._state.clear()
    calls = []

    def install(answer):
        def create(messages, **kw):
            prompt = messages[-1]["content"]
            calls.append({"prompt": prompt, "schema": "response_format" in kw})
            return _reply(answer(_passage_from(prompt), prompt, len(calls)))
        monkeypatch.setattr(C, "_create", create)
        return calls
    yield install
    C._state.clear()


def good(passage, prompt, n):
    return {"category": "C12", "framing": "talk", "specificity": 2,
            "evidence_quote": passage[:60], "rationale": "risk text about AI"}


def test_real_classifier_is_loaded_not_the_stand_in():
    from agent.stand_ins import load_tool_impls
    impl = load_tool_impls()
    assert impl["classify_passage"][1] == "real" and impl["verify_quote"][1] == "real"


def test_agent_run_with_c_classifier(sandbox, fake_model):
    calls = fake_model(good)
    s = A.run_agent("jpm", planner=A.ScriptedPlanner("jpm"), offline=True)
    assert s["unlabeled"] == 0 and s["labelled"] == s["passages"] > 0
    rows = list(csv.DictReader(open(sandbox / "agent" / "agent_labels.csv")))
    assert list(rows[0]) == A.LABEL_FIELDS
    assert {r["category"] for r in rows} == {"C12"} and all(r["quote_verified"] == "true" for r in rows)
    assert all(r["model"].startswith("classifier: gemini-3.5-flash-lite") for r in rows)
    assert calls[0]["schema"] and "CODEBOOK" in calls[0]["prompt"]       # C's v1.0 SKILL.md prompt


def test_bad_quote_gets_c_feedback_retry(sandbox, fake_model):
    def answer(passage, prompt, n):
        lab = good(passage, prompt, n)
        if "previous response was rejected" not in prompt:
            lab["evidence_quote"] = "We replaced every employee with robots."    # not in the passage
        return lab
    calls = fake_model(answer)
    s = A.run_agent("jpm", fy_start=2025, fy_end=2025, planner=A.ScriptedPlanner("jpm"), offline=True)
    assert s["unlabeled"] == 0 and s["verified"] == s["labelled"] > 0
    assert len(calls) == 2 * s["labelled"]                               # one retry per passage


def test_disallowed_pair_is_flagged_not_crashing(sandbox, fake_model):
    fake_model(lambda p, prompt, n: {**good(p, prompt, n), "framing": "use"})   # C12 allows talk only
    s = A.run_agent("jpm", fy_start=2025, fy_end=2025, planner=A.ScriptedPlanner("jpm"), offline=True)
    rows = list(csv.DictReader(open(sandbox / "agent" / "agent_labels.csv")))
    assert rows and all(r["category"] == "UNCATEGORIZED" for r in rows)
    assert all("allowed" in r["rationale"] for r in rows) and s["verified"] == 0


def test_guardrails_off_uses_c_baseline(sandbox, fake_model):
    calls = fake_model(lambda p, prompt, n: "```json\n" + json.dumps(good(p, prompt, n)) + "\n```")
    s = A.run_agent("jpm", fy_start=2025, fy_end=2025, planner=A.ScriptedPlanner("jpm"),
                    guardrails=False, offline=True)
    assert s["labelled"] > 0 and not any(c["schema"] for c in calls)
    assert all("CODEBOOK" not in c["prompt"] for c in calls)
    assert len(calls) == s["labelled"]                                   # no retries when off
