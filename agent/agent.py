"""The AI Adoption agent (Person A): a pretrained LLM plans and calls our tools.

Given a request such as "Assess Voya's AI adoption", the model (Claude, via the
Anthropic API's tool use) decides which tools to call and in what order:

  list_filings -> fetch_filing -> find_ai_passages -> get_codebook
    -> classify_passage (batches of passages)
    -> verify_quote (failed quotes: re-classify once with retry=true, then flag)
    -> score_firm -> written report citing verified quotes

Our code only runs the tools the model asks for, logs every call, and caps the number of
steps. Labels go to outputs/agent/agent_labels.csv in the team's shared format.

Run (from the project folder):
  python -m agent.agent --firm jpm                        LLM agent on JPMorgan, FY2021-2025
  python -m agent.agent --request "Assess Voya's AI adoption"
  python -m agent.agent --core                            all 8 TP3 firms, one run each
  python -m agent.agent --firm jpm --planner scripted     no LLM: fixed tool order (testing / cached fallback)
  python -m agent.agent --firm jpm --guardrails off       for Person C's with-vs-without comparison

Model providers (--provider, or AGENT_PROVIDER in .env):
  anthropic  Claude, paid API          ANTHROPIC_API_KEY   (default model claude-sonnet-5-5)
  gemini     Google, free tier         GEMINI_API_KEY      (aistudio.google.com)
  groq       Groq, free tier           GROQ_API_KEY        (console.groq.com)
  github     GitHub Models, free tier  GITHUB_TOKEN
Without --provider, the agent uses whichever key is set in .env.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))

from config import user_agent  # noqa: E402  (also loads .env)
from polite_http import PoliteSession  # noqa: E402

from agent.stand_ins import load_tool_impls  # noqa: E402
from agent.tools import AGENT_OUT, TOOL_SPECS, TOOLS, ToolContext, _firms, filing_text  # noqa: E402

LABELS_CSV = AGENT_OUT / "agent_labels.csv"
LABEL_FIELDS = ["passage_id", "category", "framing", "specificity", "evidence_quote", "quote_verified",
                "rationale", "model", "guardrails"]
DEFAULT_MODEL = os.environ.get("AGENT_MODEL", "claude-sonnet-5-5")
MAX_RESULT_CHARS = 6000
VALID_FRAMING = {"talk", "plan", "use"}
VALID_CATEGORY = re.compile(r"^(C(0\d|1[0-2])|UNCATEGORIZED)$")   # C00-C12; UNCATEGORIZED = stand-in only


# ======================================================================= tool box
class ToolBox:
    """All 7 tools the agent can call, with their schemas, and the code that runs them."""

    def __init__(self, ctx: ToolContext, guardrails: bool = True):
        self.ctx = ctx
        self.guardrails = guardrails
        self.impl = load_tool_impls()
        self.model_label = ""

    # ---- schemas the model sees
    def specs(self) -> list[dict]:
        specs = {**TOOL_SPECS, **{
            "get_codebook": {
                "description": ("Get the labelling codebook: AI-use categories (C00-C12), the talk/plan/use "
                                "rules and the 1-5 specificity rubric. Call once before classifying."),
                "input_schema": {"type": "object", "properties": {}}},
            "classify_passage": {
                "description": ("Label passages: category, framing (talk|plan|use), specificity 1-5, an exact "
                                "evidence quote and a one-sentence rationale. Give passage_ids (max 40), or an "
                                "accession to label that filing's next unlabeled passages. Set retry=true when "
                                "re-labelling passages whose quote failed verify_quote."),
                "input_schema": {"type": "object", "properties": {
                    "passage_ids": {"type": "array", "items": {"type": "string"}, "maxItems": 40},
                    "accession": {"type": "string", "description": "Label the next unlabeled passages of this 10-K."},
                    "limit": {"type": "integer", "description": "With accession: how many (default 40)."},
                    "retry": {"type": "boolean", "description": "True when re-labelling after a failed quote."}}}},
            "verify_quote": {
                "description": ("Check that each label's evidence_quote appears word for word in the 10-K. "
                                "Give passage_ids, or an accession to check every labelled passage of that 10-K. "
                                "Returns the ids that failed."),
                "input_schema": {"type": "object", "properties": {
                    "passage_ids": {"type": "array", "items": {"type": "string"}},
                    "accession": {"type": "string"}}}},
            "score_firm": {
                "description": ("Compute the firm's AI adoption index from the verified labels: mentions-only "
                                "vs use-weighted, per fiscal year. Call after labelling and verifying."),
                "input_schema": {"type": "object", "properties": {
                    "firm_id": {"type": "string"}}, "required": ["firm_id"]}},
        }}
        if not self.guardrails:                      # with-vs-without comparison: no codebook, no verify
            specs = {k: v for k, v in specs.items() if k not in ("get_codebook", "verify_quote")}
        return [{"name": k, **v} for k, v in specs.items()]

    # ---- dispatch
    def run(self, name: str, args: dict) -> dict:
        if name in TOOLS:
            return TOOLS[name](self.ctx, **args)
        method = getattr(self, f"_t_{name}", None)
        if method is None or (not self.guardrails and name in ("get_codebook", "verify_quote")):
            return {"error": f"unknown tool {name}"}
        return method(**args)

    def _t_get_codebook(self) -> dict:
        fn, kind = self.impl["get_codebook"]
        self.ctx.codebook = fn()
        return {"source": kind, "codebook": self.ctx.codebook[:MAX_RESULT_CHARS - 200]}

    def _pick(self, passage_ids, accession, limit, unlabeled_only=True) -> list[str]:
        if passage_ids:
            return list(passage_ids)[:40]
        if accession:
            ids = [pid for pid, p in self.ctx.passages.items() if p["accession"] == accession]
            if unlabeled_only:
                ids = [pid for pid in ids if pid not in self.ctx.labels]
            return sorted(ids)[: (limit or 40)]
        return []

    def _t_classify_passage(self, passage_ids=None, accession=None, limit=None, retry=False) -> dict:
        fn, kind = self.impl["classify_passage"]
        ids = self._pick(passage_ids, accession, min(limit or 40, 40))
        out, errors = [], []
        for pid in ids:
            p = self.ctx.passages.get(pid)
            if p is None:
                errors.append(f"{pid}: unknown passage (call find_ai_passages first)")
                continue
            context = {k: p.get(k) for k in ("section", "firm_id", "fiscal_year", "passage_id", "focus_text",
                                             "accession")}
            context["filing_text"] = filing_text(self.ctx, p["accession"])   # C checks quotes against the full filing
            lab = fn(p["text"], self.ctx.codebook if self.guardrails else "", retry=retry, context=context)
            problems = []
            if not VALID_CATEGORY.match(str(lab.get("category", ""))):
                problems.append(f"category '{lab.get('category')}' not in C00-C12")
            if lab.get("framing") not in VALID_FRAMING:
                problems.append(f"framing '{lab.get('framing')}' not talk/plan/use")
            try:
                lab["specificity"] = int(lab.get("specificity"))
                if not 1 <= lab["specificity"] <= 5:
                    problems.append("specificity outside 1-5")
            except (TypeError, ValueError):
                problems.append("specificity not a number")
            prev = self.ctx.labels.get(pid, {})
            lab.update(passage_id=pid, quote_verified="", guardrails="on" if self.guardrails else "off",
                       attempts=prev.get("attempts", 0) + 1, invalid="; ".join(problems))
            self.model_label = lab.get("model", kind)
            self.ctx.labels[pid] = lab
            out.append({"passage_id": pid, "category": lab.get("category"), "framing": lab.get("framing"),
                        "specificity": lab.get("specificity"), "quote": str(lab.get("evidence_quote", ""))[:120],
                        **({"invalid": lab["invalid"]} if problems else {})})
        remaining = None
        if accession:
            remaining = sum(1 for pid, p in self.ctx.passages.items()
                            if p["accession"] == accession and pid not in self.ctx.labels)
        return {"classifier": kind, "labelled": len(out), "labels": out, "errors": errors,
                **({"unlabeled_remaining_in_filing": remaining} if remaining is not None else {})}

    def _t_verify_quote(self, passage_ids=None, accession=None) -> dict:
        fn, kind = self.impl["verify_quote"]
        ids = self._pick(passage_ids, accession, 10_000, unlabeled_only=False)
        ids = [i for i in ids if i in self.ctx.labels]
        verified, failed = 0, []
        for pid in ids:
            lab, p = self.ctx.labels[pid], self.ctx.passages[pid]
            ok = bool(fn(str(lab.get("evidence_quote", "")), filing_text(self.ctx, p["accession"])))
            lab["quote_verified"] = "true" if ok else "false"
            if ok:
                verified += 1
            else:
                failed.append({"passage_id": pid, "attempts": lab.get("attempts", 1)})
        return {"checker": kind, "checked": len(ids), "verified": verified, "failed": failed,
                "instruction": ("Re-classify failed passages ONCE with retry=true, then verify them again. "
                                "Passages that fail twice stay flagged as unverified.") if failed else ""}

    def _t_score_firm(self, firm_id: str) -> dict:
        fn, kind = self.impl["score_firm"]
        labels = [self._row(lab) for lab in self.ctx.labels.values()]
        if kind == "real":
            path = write_labels(labels, firm_id, "on" if self.guardrails else "off")
            return fn(firm_id, str(path))
        return fn(firm_id, labels)

    @staticmethod
    def _row(lab: dict) -> dict:
        return {k: lab.get(k, "") for k in LABEL_FIELDS}


# ======================================================================= labels file
def write_labels(rows: list[dict], firm_id: str, guardrails: str) -> Path:
    """Merge into outputs/agent/agent_labels.csv, replacing this firm's rows for this guardrails setting."""
    AGENT_OUT.mkdir(parents=True, exist_ok=True)
    keep = []
    if LABELS_CSV.exists():
        keep = [r for r in csv.DictReader(open(LABELS_CSV, newline="", encoding="utf-8"))
                if not (r["passage_id"].startswith(firm_id + "_FY") and r["guardrails"] == guardrails)]
    with open(LABELS_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=LABEL_FIELDS, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(keep + rows, key=lambda r: (r["passage_id"], r["guardrails"])))
    return LABELS_CSV


# ======================================================================= the model
SYSTEM = """You are an analyst agent that assesses how a financial firm DISCLOSES its use of AI in its
annual reports (SEC Form 10-K). You work only through the tools provided. Firm ids: {firm_list}.

Work plan for a firm:
1. list_filings for the firm (fiscal years {fy_start}-{fy_end}).
2. For each 10-K: fetch_filing, then find_ai_passages (page with next_offset until all are seen).
3. get_codebook once.
4. classify_passage until every passage of every 10-K is labelled (use accession= to take the next
   unlabeled batch; keep calling while unlabeled_remaining_in_filing > 0).
5. verify_quote for each 10-K. For failed passages: classify_passage again ONCE with retry=true,
   then verify_quote those ids again. Do not retry more than once.
6. score_firm.
7. Finish with a short report (under 250 words): coverage (filings, passages, labelled, verified),
   the trend in mentions vs actual use by year, and 3-5 of the strongest VERIFIED "use" passages,
   each cited as passage_id with its quote. Never quote text that did not come from a verified label.
   Say plainly that this measures disclosure, not proof of internal AI use.
Be efficient: call tools, do not narrate between calls."""

SYSTEM_NO_GUARDRAILS = SYSTEM.replace("3. get_codebook once.\n", "").replace(
    "5. verify_quote for each 10-K. For failed passages: classify_passage again ONCE with retry=true,\n"
    "   then verify_quote those ids again. Do not retry more than once.\n", "")


def _get(block, key, default=None):
    return block.get(key, default) if isinstance(block, dict) else getattr(block, key, default)


class AnthropicPlanner:
    """Calls Claude through the Anthropic Messages API with our tools."""

    def __init__(self, model: str = DEFAULT_MODEL, max_tokens: int = 2048):
        try:
            import anthropic
        except ImportError as e:
            raise SystemExit("pip install anthropic   (needed for --planner llm)") from e
        if not os.environ.get("ANTHROPIC_API_KEY"):
            raise SystemExit("Set ANTHROPIC_API_KEY in .env (never commit it), or use --planner scripted")
        self.client = anthropic.Anthropic(max_retries=4)
        self.model, self.max_tokens = model, max_tokens

    def respond(self, system: str, tools: list[dict], messages: list[dict]):
        return self.client.messages.create(model=self.model, max_tokens=self.max_tokens,
                                           system=system, tools=tools, messages=messages)


PROVIDERS = {
    # name: (base_url, API-key env var, default model, where to get a key)
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY",
               "gemini-3.8-flash", "aistudio.google.com -> Get API key (free tier, no card)"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY",
             "llama-3.3-70b-versatile", "console.groq.com -> API Keys (free tier, no card)"),
    "github": ("https://models.github.ai/inference", "GITHUB_TOKEN",
               "openai/gpt-4.1-mini", "github.com -> Settings -> Developer settings -> tokens (models:read)"),
}


class OpenAICompatPlanner:
    """Calls a model through an OpenAI-compatible API (Gemini, Groq, GitHub Models, ...).

    The agent loop keeps its history in Anthropic's format; this class translates it to
    OpenAI's chat format on every call and translates the reply back, so nothing else in
    the agent changes. Free tiers have request-per-minute limits: the client retries
    rate-limit (429) errors with back-off.
    """

    def __init__(self, provider: str = "gemini", model: str | None = None, max_tokens: int = 2048):
        try:
            from openai import OpenAI
        except ImportError as e:
            raise SystemExit("pip install openai   (needed for --provider gemini/groq/github)") from e
        if provider not in PROVIDERS:
            raise SystemExit(f"unknown provider '{provider}'; choose from {', '.join(PROVIDERS)}")
        base_url, key_var, default_model, where = PROVIDERS[provider]
        key = os.environ.get(key_var, "").strip()
        if not key:
            raise SystemExit(f"Set {key_var} in .env (get one at {where}), or use --planner scripted")
        self.client = OpenAI(api_key=key, base_url=base_url, max_retries=8)
        self.model = model if model and not model.startswith("claude") else default_model
        self.provider, self.max_tokens = provider, max_tokens

    @staticmethod
    def to_openai(system: str, tools: list[dict], messages: list[dict]) -> tuple[list[dict], list[dict]]:
        """Anthropic-style history and tool specs -> OpenAI chat messages and tools."""
        out = [{"role": "system", "content": system}]
        for m in messages:
            content = m["content"]
            if isinstance(content, str):
                out.append({"role": m["role"], "content": content})
                continue
            if m["role"] == "assistant":
                text = "".join(_get(b, "text", "") for b in content if _get(b, "type") == "text")
                calls = []
                for b in content:
                    if _get(b, "type") != "tool_use":
                        continue
                    call = {"id": _get(b, "id"), "type": "function",
                            "function": {"name": _get(b, "name"),
                                         "arguments": json.dumps(_get(b, "input", {}) or {})}}
                    if _get(b, "extra_content"):   # Gemini 3 thought signature: must be sent back as-is
                        call["extra_content"] = _get(b, "extra_content")
                    calls.append(call)
                msg = {"role": "assistant", "content": text or None}
                if calls:
                    msg["tool_calls"] = calls
                out.append(msg)
            else:
                for b in content:
                    if _get(b, "type") == "tool_result":
                        out.append({"role": "tool", "tool_call_id": _get(b, "tool_use_id"),
                                    "content": _get(b, "content", "")})
                    elif _get(b, "type") == "text":
                        out.append({"role": "user", "content": _get(b, "text", "")})
        oa_tools = []
        for t in tools:
            fn = {"name": t["name"], "description": t["description"]}
            if t["input_schema"].get("properties"):           # Gemini rejects an empty parameter object
                fn["parameters"] = t["input_schema"]
            oa_tools.append({"type": "function", "function": fn})
        return out, oa_tools

    @staticmethod
    def from_openai(choice_message, n_call: int = 0) -> dict:
        """OpenAI reply message -> Anthropic-style {content, stop_reason}."""
        blocks = []
        text = _get(choice_message, "content")
        if text:
            blocks.append({"type": "text", "text": text})
        for i, tc in enumerate(_get(choice_message, "tool_calls") or []):
            fn = _get(tc, "function")
            raw = _get(fn, "arguments") or "{}"
            try:
                args = json.loads(raw) if isinstance(raw, str) else dict(raw)
            except json.JSONDecodeError:
                args = {"_unparsed_arguments": raw}
            block = {"type": "tool_use", "id": _get(tc, "id") or f"call_{n_call}_{i}",
                     "name": _get(fn, "name"), "input": args}
            extra = _get(tc, "extra_content")
            if extra:                              # keep Gemini's thought_signature for the next turn
                block["extra_content"] = extra.model_dump() if hasattr(extra, "model_dump") else extra
            blocks.append(block)
        return {"content": blocks,
                "stop_reason": "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"}

    def respond(self, system: str, tools: list[dict], messages: list[dict]):
        oa_messages, oa_tools = self.to_openai(system, tools, messages)
        resp = self.client.chat.completions.create(model=self.model, messages=oa_messages, tools=oa_tools,
                                                   max_tokens=self.max_tokens)
        return self.from_openai(resp.choices[0].message, len(messages))


def model_error_message(e: Exception) -> str:
    """A one-line, human-readable reason for a failed model call."""
    status = getattr(e, "status_code", None)
    body = ""
    resp = getattr(e, "response", None)
    try:
        body = resp.text if resp is not None else ""
    except Exception:  # noqa: BLE001
        body = ""
    hint = {401: "the API key was rejected - check it in .env",
            403: "this key may not use this model - check access in the provider's console",
            404: "model not found - check the model name (--model)",
            429: "rate or daily limit reached - wait and re-run, or use another model",
            500: "the provider's server failed - try again later",
            503: "the model is overloaded or unavailable - try again later or pick another model (--model)"
            }.get(status, "")
    detail = body.strip().replace("\n", " ")[:200]
    return f"{type(e).__name__}" + (f" {status}" if status else "") + (f" ({hint})" if hint else "") + \
        (f" | provider said: {detail}" if detail else "")


def make_planner(provider: str, model: str | None):
    """The model behind the agent: anthropic (Claude) or a free OpenAI-compatible provider."""
    if provider == "anthropic":
        return AnthropicPlanner(model or DEFAULT_MODEL)
    return OpenAICompatPlanner(provider, model)


def default_provider() -> str:
    if os.environ.get("AGENT_PROVIDER"):
        return os.environ["AGENT_PROVIDER"]
    for name, (_, key_var, _, _) in PROVIDERS.items():
        if os.environ.get(key_var) and not os.environ.get("ANTHROPIC_API_KEY"):
            return name
    return "anthropic"


# ======================================================================= the loop
def run_agent(firm_id: str | None = None, request: str | None = None, fy_start: int = 2021, fy_end: int = 2025,
              planner=None, max_steps: int = 120, guardrails: bool = True, offline: bool = False,
              on_event: Callable[[dict], None] | None = None) -> dict:
    """Run one agent conversation. Returns a summary; writes trace, report and labels."""
    firms = _firms()
    run_id = f"{datetime.now():%Y%m%d_%H%M%S}_{firm_id or 'request'}_{'g' if guardrails else 'nog'}"
    run_dir = AGENT_OUT / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    trace_path = run_dir / "trace.jsonl"
    ctx = ToolContext(session=PoliteSession(user_agent(), offline=offline), guardrails=guardrails)
    box = ToolBox(ctx, guardrails)
    planner = planner or AnthropicPlanner()
    model_name = getattr(planner, "model", type(planner).__name__)

    def log(event: dict) -> None:
        event = {"time": datetime.now().isoformat(timespec="seconds"), **event}
        with open(trace_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event, default=str) + "\n")
        if on_event:
            on_event(event)
        if event["type"] == "tool_call":
            print(f"[{event['step']:>3}] -> {event['tool']}({json.dumps(event['input'])[:90]})")
        elif event["type"] == "tool_result":
            print(f"      <- {event['summary'][:110]}  ({event['seconds']:.1f}s)")
        elif event["type"] == "model_text" and event["text"].strip():
            print(f"      model: {event['text'].strip()[:160]}")

    firm_list = ", ".join(f"{k} ({v['name']})" for k, v in firms.items() if v.get("tp3_core", "y") == "y")
    system = (SYSTEM if guardrails else SYSTEM_NO_GUARDRAILS).format(
        firm_list=firm_list, fy_start=fy_start, fy_end=fy_end)
    if not request:
        request = f"Assess {firms[firm_id]['name']}'s (firm_id '{firm_id}') AI adoption from its 10-Ks, FY{fy_start}-FY{fy_end}."
    messages: list[dict] = [{"role": "user", "content": request}]
    log({"type": "start", "request": request, "model": model_name, "guardrails": guardrails,
         "tools": [t["name"] for t in box.specs()], "impl": {k: v[1] for k, v in box.impl.items()}})

    report, steps, stop = "", 0, "max_steps"
    while steps < max_steps:
        steps += 1
        try:
            resp = planner.respond(system, box.specs(), messages)
        except Exception as e:  # noqa: BLE001 - model service down, bad key, unknown model, quota...
            stop = f"model_error: {model_error_message(e)}"
            log({"type": "model_error", "step": steps, "error": stop})
            print(f"\nMODEL SERVICE ERROR at step {steps}: {model_error_message(e)}")
            print("Work done so far is saved. Re-run later (finished filings are cached), or try --model.")
            break
        content = _get(resp, "content", [])
        messages.append({"role": "assistant", "content": content})
        results = []
        for block in content:
            btype = _get(block, "type")
            if btype == "text":
                report = _get(block, "text", "")
                log({"type": "model_text", "step": steps, "text": report})
            elif btype == "tool_use":
                name, args, tid = _get(block, "name"), dict(_get(block, "input", {}) or {}), _get(block, "id")
                log({"type": "tool_call", "step": steps, "tool": name, "input": args})
                t0 = time.time()
                try:
                    result, is_error = box.run(name, args), False
                except Exception as e:  # noqa: BLE001 - the model sees the error and can recover
                    result, is_error = {"error": f"{type(e).__name__}: {e}"}, True
                text = fit_result(result)
                log({"type": "tool_result", "step": steps, "tool": name, "seconds": time.time() - t0,
                     "is_error": is_error, "summary": _summary(name, result), "result": text[:2000]})
                results.append({"type": "tool_result", "tool_use_id": tid, "content": text,
                                **({"is_error": True} if is_error else {})})
        if not results:
            stop = _get(resp, "stop_reason", "end_turn") or "end_turn"
            break
        messages.append({"role": "user", "content": results})

    return _finish(box, firm_id or _guess_firm(ctx), run_dir, report, steps, stop, model_name, log)


def fit_result(result: dict, max_chars: int | None = None) -> str:
    """JSON text of a tool result that fits in max_chars and is ALWAYS valid JSON.

    Long results are shortened by dropping items from the end of their longest list, never
    by cutting the text mid-way. For find_ai_passages, next_offset is moved back so the
    dropped passages come in the next page and nothing is skipped.
    """
    max_chars = max_chars or MAX_RESULT_CHARS
    text = json.dumps(result, default=str)
    if len(text) <= max_chars:
        return text
    r = json.loads(text)                                   # a copy we can shrink
    shortened = []
    while len(text) > max_chars:
        lists = {k: v for k, v in r.items() if isinstance(v, list) and v}
        if not lists:
            break
        key = max(lists, key=lambda k: len(json.dumps(lists[k], default=str)))
        keep = len(lists[key]) - max(1, len(lists[key]) // 4)
        r[key] = lists[key][:keep]
        if key not in shortened:
            shortened.append(key)
        if key == "passages" and "offset" in r and "total_passages" in r:
            r["returned"] = len(r["passages"])
            end = r["offset"] + r["returned"]
            r["next_offset"] = end if end < r["total_passages"] else None
        text = json.dumps(r, default=str)
    if shortened:
        r["note"] = (f"Shortened to fit: {', '.join(shortened)} list(s) cut. "
                     + ("Use next_offset to get the rest." if "passages" in shortened else
                        "All items were still processed; only this summary is shorter."))
        text = json.dumps(r, default=str)
    if len(text) > max_chars:                              # no lists left to cut: report, still valid JSON
        text = json.dumps({"error": "result too large to return", "keys": sorted(r)})
    return text


def _guess_firm(ctx: ToolContext) -> str:
    ids = {p["firm_id"] for p in ctx.passages.values()} or {f["firm_id"] for f in ctx.filings.values()}
    return sorted(ids)[0] if ids else "unknown"


def _summary(name: str, r: dict) -> str:
    if "error" in r:
        return f"ERROR {r['error']}"
    if name == "list_filings":
        return f"{len(r['filings'])} 10-Ks; missing {r['missing_fiscal_years'] or 'none'}"
    if name == "fetch_filing":
        return f"FY{r['fiscal_year']} {r['words']:,} words, {len(r['sections_found'])} sections"
    if name == "find_ai_passages":
        return f"{r['total_passages']} passages; returned {r['returned']} from {r['offset']}"
    if name == "classify_passage":
        fr = {}
        for lab in r["labels"]:
            fr[lab["framing"]] = fr.get(lab["framing"], 0) + 1
        return f"{r['labelled']} labelled {fr} ({r['classifier']})"
    if name == "verify_quote":
        return f"{r['verified']}/{r['checked']} verified, {len(r['failed'])} failed"
    if name == "get_codebook":
        return f"codebook ({r['source']}), {len(r['codebook'])} chars"
    return json.dumps(r, default=str)[:110]


def _finish(box: ToolBox, firm_id: str, run_dir: Path, report: str, steps: int, stop: str,
            model_name: str, log) -> dict:
    ctx = box.ctx
    # Safety net: labels the agent never sent to verify_quote are checked by code, and say so.
    fn, _ = box.impl["verify_quote"]
    posthoc = 0
    for lab in ctx.labels.values():
        if lab.get("quote_verified") == "":
            p = ctx.passages[lab["passage_id"]]
            lab["quote_verified"] = "true" if fn(str(lab.get("evidence_quote", "")),
                                                 filing_text(ctx, p["accession"])) else "false"
            posthoc += 1
    for lab in ctx.labels.values():
        if lab.get("invalid") and box.guardrails:
            lab["quote_verified"] = "false"           # fixed label set: invalid labels never count
        lab["model"] = f"classifier: {lab.get('model') or 'unknown'} | agent: {model_name}"
    rows = [ToolBox._row(lab) for lab in ctx.labels.values()]
    if rows:
        write_labels(rows, firm_id, "on" if box.guardrails else "off")
    unlabeled = [pid for pid in ctx.passages if pid not in ctx.labels]
    summary = {"firm_id": firm_id, "run_dir": str(run_dir), "steps": steps, "stop_reason": stop,
               "filings": len(ctx.filings), "passages": len(ctx.passages), "labelled": len(rows),
               "verified": sum(r["quote_verified"] == "true" for r in rows),
               "unverified": sum(r["quote_verified"] != "true" for r in rows),
               "unlabeled": len(unlabeled), "checked_by_code_not_agent": posthoc,
               "tool_impls": {k: v[1] for k, v in box.impl.items()}, "labels_file": str(LABELS_CSV)}
    (run_dir / "report.md").write_text(report or "(no report: run stopped early)", encoding="utf-8")
    (run_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    log({"type": "finish", **summary})
    print(f"\n{firm_id}: {summary['labelled']} labels ({summary['verified']} verified), "
          f"{summary['unlabeled']} unlabeled, {steps} steps, stop: {stop}")
    if unlabeled:
        print(f"WARNING: {len(unlabeled)} passages were never labelled - raise --max-steps or re-run.")
    print(f"Trace: {run_dir / 'trace.jsonl'}   Report: {run_dir / 'report.md'}")
    return summary


# ======================================================================= scripted planner
class ScriptedPlanner:
    """No LLM: emits the standard tool sequence as if it were a model. Used for tests, for a
    cached fallback run, and to check the pipeline without an API key. Labels it produces say
    'scripted' in the model column - never present them as the agent's decisions."""

    model = "scripted (no LLM)"

    def __init__(self, firm_id: str, fy_start: int = 2021, fy_end: int = 2025):
        self.firm_id, self.fy = firm_id, (fy_start, fy_end)
        self._n = 0

    def _call(self, name, args):
        self._n += 1
        return {"content": [{"type": "tool_use", "id": f"s{self._n}", "name": name, "input": args}],
                "stop_reason": "tool_use"}

    def respond(self, system, tools, messages):
        names = {t["name"] for t in tools}
        last = messages[-1]["content"]
        res = json.loads(last[0]["content"]) if isinstance(last, list) else None
        prev = messages[-2]["content"][0]["name"] if len(messages) > 1 else None
        if prev is None:
            return self._call("list_filings", {"firm_id": self.firm_id, "fy_start": self.fy[0], "fy_end": self.fy[1]})
        if prev == "list_filings":
            self.queue = [f["accession"] for f in res["filings"]]
            self.todo = list(self.queue)
            return self._call("fetch_filing", {"accession": self.todo[0]})
        if prev == "fetch_filing":
            return self._call("find_ai_passages", {"accession": res["accession"], "limit": 100})
        if prev == "find_ai_passages":
            if res.get("next_offset"):
                return self._call("find_ai_passages", {"accession": res["accession"], "offset": res["next_offset"], "limit": 100})
            self.todo.pop(0)
            if self.todo:
                return self._call("fetch_filing", {"accession": self.todo[0]})
            self.todo = list(self.queue)
            if "get_codebook" in names:
                return self._call("get_codebook", {})
            return self._call("classify_passage", {"accession": self.todo[0]})
        if prev == "get_codebook":
            return self._call("classify_passage", {"accession": self.todo[0]})
        if prev == "classify_passage":
            if res.get("unlabeled_remaining_in_filing"):
                return self._call("classify_passage", {"accession": self.todo[0]})
            if "passage_ids" in messages[-2]["content"][0]["input"]:        # a retry batch
                return self._call("verify_quote", {"passage_ids": messages[-2]["content"][0]["input"]["passage_ids"]})
            if "verify_quote" in names:
                return self._call("verify_quote", {"accession": self.todo[0]})
            self.todo.pop(0)
            return self._call("classify_passage", {"accession": self.todo[0]}) if self.todo else \
                self._call("score_firm", {"firm_id": self.firm_id})
        if prev == "verify_quote":
            retry_ids = [f["passage_id"] for f in res["failed"] if f["attempts"] < 2]
            if retry_ids:
                return self._call("classify_passage", {"passage_ids": retry_ids[:40], "retry": True})
            self.todo.pop(0)
            return self._call("classify_passage", {"accession": self.todo[0]}) if self.todo else \
                self._call("score_firm", {"firm_id": self.firm_id})
        if prev == "score_firm":
            return {"content": [{"type": "text", "text": "Scripted run complete (no LLM report)."}],
                    "stop_reason": "end_turn"}
        return {"content": [{"type": "text", "text": "done"}], "stop_reason": "end_turn"}


# ======================================================================= CLI
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--firm", help="firm_id, e.g. jpm")
    g.add_argument("--core", action="store_true", help="all firms with tp3_core = y, one run each")
    g.add_argument("--request", help='free-text request, e.g. "Assess Voya\'s AI adoption"')
    ap.add_argument("--fy", nargs=2, type=int, default=[2021, 2025], metavar=("START", "END"))
    ap.add_argument("--planner", choices=["llm", "scripted"], default="llm")
    ap.add_argument("--provider", choices=["anthropic", *PROVIDERS], default=None,
                    help="who runs the model: anthropic (Claude, paid) or gemini/groq/github (free tiers). "
                         "Default: AGENT_PROVIDER in .env, else whichever key you have set")
    ap.add_argument("--model", default=None, help="model name (default depends on the provider)")
    ap.add_argument("--max-steps", type=int, default=120)
    ap.add_argument("--guardrails", choices=["on", "off"], default="on")
    ap.add_argument("--offline", action="store_true", help="use cached SEC files only")
    a = ap.parse_args()

    firm_ids = [a.firm] if a.firm else ([f for f, r in _firms().items() if r.get("tp3_core") == "y"] if a.core else [None])
    for fid in firm_ids:
        if a.planner == "scripted" and fid is None:
            raise SystemExit("--planner scripted needs --firm or --core")
        planner = (ScriptedPlanner(fid, *a.fy) if a.planner == "scripted"
                   else make_planner(a.provider or default_provider(), a.model or os.environ.get("AGENT_MODEL")))
        run_agent(fid, a.request, a.fy[0], a.fy[1], planner, a.max_steps, a.guardrails == "on", a.offline)


if __name__ == "__main__":
    main()
