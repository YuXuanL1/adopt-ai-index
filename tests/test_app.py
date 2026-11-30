"""Ask-the-agent app: the agent's choice of tools, safe output handling, replays and the HTTP stream.
A fake model stands in for the LLM, so no API key or network is needed."""
import hashlib
import json
import shutil
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import agent.agent as A  # noqa: E402
from app import agent_bridge as B  # noqa: E402


class FakeModel:
    """Answers like an LLM would: one lookup, then a written answer."""
    model = "fake-model"

    def __init__(self, firm_ids=("bac",)):
        self.firm_ids, self.seen_tools, self.seen_system, self.n = list(firm_ids), None, "", 0

    def respond(self, system, tools, messages):
        self.n += 1
        self.seen_tools, self.seen_system = [t["name"] for t in tools], system
        if self.n == 1:
            return {"content": [{"type": "tool_use", "id": "t1", "name": "lookup_published_results",
                                 "input": {"firm_ids": self.firm_ids}}], "stop_reason": "tool_use"}
        result = json.loads(messages[-1]["content"][0]["content"])
        self.result = result
        return {"content": [{"type": "text", "text": "Bank of America's AI text is almost all risk language."}],
                "stop_reason": "end_turn"}


def _md5(p: Path) -> str:
    return hashlib.md5(p.read_bytes()).hexdigest() if p.exists() else "missing"


@pytest.fixture()
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("EDGAR_USER_AGENT", "Test Team test@example.edu")
    monkeypatch.setattr(B, "REPLAYS", tmp_path / "replays")
    before = {f: _md5(f) for f in B.OFFICIAL_FILES}
    runs_before = set((A.AGENT_OUT / "runs").glob("*")) if (A.AGENT_OUT / "runs").exists() else set()
    yield tmp_path
    for d in set((A.AGENT_OUT / "runs").glob("*")) - runs_before:      # leave no test runs behind
        shutil.rmtree(d, ignore_errors=True)
    assert {f: _md5(f) for f in B.OFFICIAL_FILES} == before, "official labels/passages changed"


def test_lookup_fits_in_one_tool_result_for_all_firms():
    r = B.lookup_published_results()
    assert len(r["firms"]) == 8
    assert A.fit_result(r) == json.dumps(r)                 # no firm gets cut off
    bac = next(f for f in r["firms"] if f["firm_id"] == "bac")
    fy25 = dict(zip(r["year_columns"], bac["years"][-1]))
    assert fy25["fy"] == 2025 and fy25["index"] == 0 and fy25["about_risk"] > fy25["about_business_use"]
    assert B.lookup_published_results(["ZZZ"])["unknown_firm_ids"] == ["zzz"]


def test_agent_chooses_lookup_and_answers(env):
    events, fake = [], FakeModel()
    summary = B.run_question("Why does Bank of America score 0?", on_event=events.append, planner=fake)
    types = [e["type"] for e in events]
    assert types[:2] == ["status", "start"] and "tool_call" in types and types[-1] == "finish"
    assert fake.seen_tools[0] == "lookup_published_results" and "verify_quote" in fake.seen_tools
    assert "Decide how to answer" in fake.seen_system
    assert fake.result["firms"][0]["firm_id"] == "bac"
    res = next(e for e in events if e["type"] == "tool_result")
    assert res["summary"].startswith("Verified results for 1 firm(s) (Bank of America")
    assert summary["stop_reason"] == "end_turn"
    assert len(B.list_replays()) == 1                      # finished runs become replays
    assert A.ToolBox is not B.AppToolBox and "Decide how to answer" not in A.SYSTEM   # agent left as it was


def test_guardrails_off_has_no_shortcut_to_verified_results(env):
    fake = FakeModel()
    B.run_question("Assess Voya", guardrails=False, planner=fake, save_replay=False)
    assert "lookup_published_results" not in fake.seen_tools
    assert "verify_quote" not in fake.seen_tools and "get_codebook" not in fake.seen_tools
    assert "unknown tool" in json.dumps(fake.result)


def test_one_live_run_at_a_time_and_input_checks(env):
    with pytest.raises(ValueError):
        B.run_question("   ")
    with pytest.raises(ValueError):
        B.run_question("x" * 500)
    assert B._LIVE_LOCK.acquire(blocking=False)
    try:
        with pytest.raises(RuntimeError):
            B.run_question("Compare JPMorgan and Schwab", planner=FakeModel())
    finally:
        B._LIVE_LOCK.release()


def test_model_failure_is_reported_not_raised(env):
    class Broken:
        model = "broken"

        def respond(self, *a):
            raise RuntimeError("quota exceeded")
    events = []
    out = B.run_question("Compare JPMorgan and Schwab", on_event=events.append, planner=Broken())
    assert any(e["type"] == "model_error" for e in events) and "model_error" in out["stop_reason"]
    assert not B._LIVE_LOCK.locked()


def test_replay_streams_recorded_events(env):
    events = [{"type": "start", "time": "2026-11-29T10:00:00", "model": "m"},
              {"type": "tool_call", "time": "2026-11-29T10:00:05", "tool": "list_filings", "input": {}},
              {"type": "finish", "time": "2026-11-29T10:00:06"}]
    p = B.save_replay_file("Assess JPMorgan", True, events)
    waits = []
    out = list(B.replay_events(p.stem, sleep=waits.append))
    assert [e["type"] for e in out] == ["replay_meta", "start", "tool_call", "finish"] and all(e["replay"] for e in out)
    assert waits == [1.5, 1.0]                              # 5 s gap capped at 1.5 s
    with pytest.raises(FileNotFoundError):
        list(B.replay_events("../../etc/passwd"))


def test_http_stream(env, monkeypatch):
    uvicorn = pytest.importorskip("uvicorn")
    pytest.importorskip("starlette")
    from app.server import app
    monkeypatch.setattr(B, "live_status", lambda: {"live_available": True, "provider": "fake", "reason": ""})
    real = B.run_question
    monkeypatch.setattr(B, "run_question", lambda q, g, on_event=None: real(q, g, on_event=on_event, planner=FakeModel()))
    cfg = uvicorn.Config(app, host="127.0.0.1", port=8765, log_level="error")
    server = uvicorn.Server(cfg)
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(50):
        if server.started:
            break
        time.sleep(0.1)
    try:
        base = "http://127.0.0.1:8765"
        assert "Ask the agent" in urllib.request.urlopen(base + "/").read().decode()
        assert json.loads(urllib.request.urlopen(base + "/api/status").read())["live_available"]
        req = urllib.request.Request(base + "/api/ask", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"question": "Why does Bank of America score 0?", "mode": "live"}).encode())
        body = urllib.request.urlopen(req, timeout=30).read().decode()
        evs = [json.loads(l[6:]) for l in body.splitlines() if l.startswith("data: ")]
        assert [e["type"] for e in evs][-1] == "done"
        call = next(e for e in evs if e["type"] == "tool_call")
        assert call["label"] == "Read the team's verified index results"
        rid = B.list_replays()[0]["id"]
        req = urllib.request.Request(base + "/api/ask", method="POST", headers={"Content-Type": "application/json"},
                                     data=json.dumps({"mode": "replay", "replay_id": rid, "speed": 50}).encode())
        body = urllib.request.urlopen(req, timeout=30).read().decode()
        assert '"replay": true' in body and '"type": "done"' in body
    finally:
        server.should_exit = True
        th.join(timeout=5)


def test_stopped_run_files_are_restored_on_startup(env):
    f = B.OFFICIAL_FILES[0]
    backup = f.with_suffix(f.suffix + ".app_backup")
    shutil.copy2(f, backup)
    original = f.read_bytes()
    f.write_text("half-written by a killed run")
    assert B.recover_backups() == [f.name]
    assert f.read_bytes() == original and not backup.exists()


def test_model_errors_get_a_plain_reason():
    assert "overloaded" in B.explain_model_error("InternalServerError 503")
    assert "limit" in B.explain_model_error("RateLimitError 429")
    assert B.explain_model_error("something else") == "something else"


def test_dashboard_origin_can_call_the_api(monkeypatch):
    import importlib
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://dash.example.app")
    import app.server as S
    S = importlib.reload(S)
    assert any(m.cls.__name__ == "CORSMiddleware" for m in S.app.user_middleware)
    monkeypatch.delenv("ALLOWED_ORIGINS")
    S = importlib.reload(S)
    assert not S.app.user_middleware
