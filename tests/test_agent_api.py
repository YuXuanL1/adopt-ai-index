"""The real Anthropic SDK client against a mock HTTP server: checks that every request the
agent loop sends is well-formed (tools, tool_result blocks, assistant content echoed back).
No API key or network needed."""
import json
import sys
from pathlib import Path

import pytest

anthropic = pytest.importorskip("anthropic")
try:                                    # newer SDKs use the httpx2 package, older ones httpx
    import httpx2 as httpx
except ImportError:
    httpx = pytest.importorskip("httpx")

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_agent import A, sandbox  # noqa: E402,F401  (fixture reused)


def test_real_sdk_round_trip(sandbox, monkeypatch):
    requests = []
    brain = A.ScriptedPlanner("jpm")               # decides the "model's" next call server-side

    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        requests.append(body)
        assert body["model"] == "claude-test" and body["tools"] and body["system"]
        for t in body["tools"]:
            assert set(t) >= {"name", "description", "input_schema"}
        for m in body["messages"]:
            if m["role"] == "user" and isinstance(m["content"], list):
                assert all(c["type"] == "tool_result" and c["tool_use_id"] for c in m["content"])
        r = brain.respond(body["system"], body["tools"], body["messages"])
        return httpx.Response(200, json={
            "id": f"msg_{len(requests)}", "type": "message", "role": "assistant", "model": "claude-test",
            "content": r["content"], "stop_reason": r["stop_reason"], "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 5}})

    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    planner = A.AnthropicPlanner("claude-test")
    planner.client = anthropic.Anthropic(api_key="test-key", base_url="http://mock",
                                         http_client=httpx.Client(transport=httpx.MockTransport(handler)))
    s = A.run_agent("jpm", planner=planner, offline=True)
    assert s["unlabeled"] == 0 and s["labelled"] > 0 and s["stop_reason"] == "end_turn"
    assert len(requests) == s["steps"]
    # the assistant's tool_use blocks were sent back exactly as the API returned them
    last = requests[-1]["messages"]
    assert any(m["role"] == "assistant" and m["content"][0]["type"] == "tool_use" for m in last)


def _to_anthropic(oa_messages):
    """Mock-server helper: OpenAI chat history -> the Anthropic-style history ScriptedPlanner reads."""
    out = []
    for m in oa_messages[1:]:                                  # skip system
        if m["role"] == "user":
            out.append({"role": "user", "content": m["content"]})
        elif m["role"] == "assistant":
            out.append({"role": "assistant", "content": [
                {"type": "tool_use", "id": c["id"], "name": c["function"]["name"],
                 "input": json.loads(c["function"]["arguments"])} for c in m.get("tool_calls") or []]})
        elif m["role"] == "tool":
            if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                out[-1]["content"].append({"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]})
            else:
                out.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": m["tool_call_id"],
                                                         "content": m["content"]}]})
    return out


def test_openai_compatible_provider_round_trip(sandbox, monkeypatch):
    openai = pytest.importorskip("openai")
    import httpx as hx                                         # the openai SDK uses httpx
    requests = []
    brain = A.ScriptedPlanner("jpm")

    def handler(req):
        body = json.loads(req.content)
        requests.append(body)
        assert body["model"] == "gemini-3.8-flash" and body["messages"][0]["role"] == "system"
        assert all(t["type"] == "function" for t in body["tools"])
        for t in body["tools"]:                                # Gemini: no empty parameter objects
            assert "parameters" not in t["function"] or t["function"]["parameters"]["properties"]
        for m in body["messages"]:                             # Gemini 3: every past call must carry its signature
            for tc in m.get("tool_calls") or []:
                assert tc.get("extra_content", {}).get("google", {}).get("thought_signature") == "sig-" + tc["id"]
        r = brain.respond(body["messages"][0]["content"], [{"name": t["function"]["name"]} for t in body["tools"]],
                          _to_anthropic(body["messages"]))
        calls = [{"id": b["id"], "type": "function",
                  "function": {"name": b["name"], "arguments": json.dumps(b["input"])},
                  "extra_content": {"google": {"thought_signature": "sig-" + b["id"]}}}
                 for b in r["content"] if b["type"] == "tool_use"]
        text = "".join(b.get("text", "") for b in r["content"] if b["type"] == "text") or None
        return hx.Response(200, json={"id": "x", "object": "chat.completion", "created": 0, "model": body["model"],
                                      "choices": [{"index": 0, "finish_reason": "tool_calls" if calls else "stop",
                                                   "message": {"role": "assistant", "content": text,
                                                               **({"tool_calls": calls} if calls else {})}}],
                                      "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    planner = A.OpenAICompatPlanner("gemini", "claude-sonnet-5-5")   # a Claude model name falls back to Gemini's default
    planner.client = openai.OpenAI(api_key="k", base_url="http://mock/v1",
                                   http_client=hx.Client(transport=hx.MockTransport(handler)))
    s = A.run_agent("jpm", planner=planner, offline=True)
    assert s["unlabeled"] == 0 and s["labelled"] > 0 and len(requests) == s["steps"]
    assert any(m["role"] == "tool" for m in requests[-1]["messages"])
    assert any(m.get("tool_calls") for m in requests[-1]["messages"])     # signatures were checked on real calls


def test_missing_free_key_gives_clear_message(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="aistudio.google.com"):
        A.OpenAICompatPlanner("gemini")
