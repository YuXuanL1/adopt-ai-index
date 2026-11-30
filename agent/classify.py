"""Person C's classifier, plugged into the agent (replaces the stand-in automatically).

The agent calls   classify_passage(passage_text, codebook, retry=False, context=None) -> dict
and this file forwards to Person C's code in src/:

  guardrails ON  (codebook given)  -> src.part3_agent_classifier.classify_agent_passage
       C's frozen v1.0 SKILL.md prompt, strict JSON schema, label validation (allowed
       category/framing pairs, C00 => specificity 1), quote checked against the FULL filing,
       one feedback retry, persistent failures flagged.
  guardrails OFF (codebook == "")  -> C's baseline from src.part3_evaluate_guardrails_off
       minimal prompt, no schema, no retry, no repair - the comparison run for section 6.

Only the model call lives here, so it can use the agent's provider settings and retry
free-tier rate limits (429) patiently. All labelling logic is C's, unchanged.
Settings come from .env: AGENT_PROVIDER (gemini | openai | groq | github) and
CLASSIFIER_MODEL (else AGENT_MODEL, else C's default gemini-3.5-flash-lite).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT, ROOT / "src"):            # C's modules import both "src.x" and plain "x"
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from src.part3_classify_passage import ClassificationError, Rules  # noqa: E402
from src.part3_agent_classifier import classify_agent_passage    # noqa: E402

_PROVIDERS = {   # OpenAI-compatible endpoints: (base_url, key variable, default model)
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai/", "GEMINI_API_KEY", "gemini-3.5-flash-lite"),
    "openai": (None, "OPENAI_API_KEY", "gpt-4.1-mini"),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "llama-3.3-70b-versatile"),
    "github": ("https://models.github.ai/inference", "GITHUB_TOKEN", "openai/gpt-4.1-mini"),
}
_state: dict = {}


def _setup():
    """One client and one copy of C's rules for the whole run."""
    if not _state:
        from openai import OpenAI
        provider = (os.environ.get("AGENT_PROVIDER") or "gemini").strip().lower()
        if provider not in _PROVIDERS:
            provider = "gemini"
        base_url, key_var, default_model = _PROVIDERS[provider]
        key = os.environ.get(key_var, "").strip()
        if not key:
            raise SystemExit(f"Classifier needs {key_var} in .env")
        model = os.environ.get("CLASSIFIER_MODEL") or os.environ.get("AGENT_MODEL") or default_model
        if model.startswith("claude"):
            model = default_model
        _state.update(client=OpenAI(api_key=key, base_url=base_url, max_retries=8),
                      model=model, rules=Rules.load(), min_gap=float(os.environ.get("CLASSIFIER_MIN_GAP", "0")),
                      last=0.0)
    return _state


def _create(**kwargs):
    """chat.completions.create with an optional gap between calls (free-tier per-minute limits)."""
    s = _setup()
    wait = s["min_gap"] - (time.monotonic() - s["last"])
    if wait > 0:
        time.sleep(wait)
    try:
        return s["client"].chat.completions.create(model=s["model"], temperature=0, **kwargs)
    finally:
        s["last"] = time.monotonic()


def _call_with_schema(prompt: str, schema: dict) -> dict:
    """The same call as C's classify_with_openai: strict JSON schema, temperature 0."""
    resp = _create(messages=[{"role": "user", "content": prompt}],
                   response_format={"type": "json_schema",
                                    "json_schema": {"name": "passage_classification", "strict": True,
                                                    "schema": schema}})
    content = resp.choices[0].message.content
    if not content:
        raise ClassificationError("Model returned an empty response")
    return json.loads(content)


def _failed(reason: str, model: str) -> dict:
    """A row the agent will flag (invalid category) instead of crashing the run."""
    return {"category": "UNCATEGORIZED", "framing": "talk", "specificity": 1, "evidence_quote": "",
            "rationale": f"classifier could not produce a valid label: {reason}"[:400], "model": model,
            "verification_status": "flagged"}


def _guardrails_off(passage: str) -> dict:
    """C's baseline: no codebook, no schema, no retry, no repair."""
    from src.part3_evaluate_guardrails_off import build_baseline_prompt, parse_response
    s = _setup()
    resp = _create(messages=[{"role": "user", "content": build_baseline_prompt(passage, s["rules"])}])
    raw = resp.choices[0].message.content or ""
    try:
        out = parse_response(raw)
    except (ValueError, json.JSONDecodeError):
        return _failed(f"unparseable response: {raw[:120]!r}", s["model"])
    out["model"] = s["model"]
    return out


def classify_passage(passage_text: str, codebook: str, retry: bool = False, context: dict | None = None) -> dict:
    """Agent interface -> Person C's classifier. Returns category, framing, specificity,
    evidence_quote, rationale, model (+ C's quote_verified / verification_status)."""
    s = _setup()
    if not codebook:                       # the agent passes "" when guardrails are off
        return _guardrails_off(passage_text)
    filing = (context or {}).get("filing_text") or passage_text
    try:
        return classify_agent_passage(passage=passage_text, filing_text=filing,
                                      model_call=_call_with_schema, model_name=s["model"], rules=s["rules"])
    except (ClassificationError, ValueError, TypeError) as e:
        return _failed(str(e), s["model"])
