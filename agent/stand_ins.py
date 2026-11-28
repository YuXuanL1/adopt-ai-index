"""Stand-ins for teammates' tools, so the agent runs end to end before theirs are ready.

Each stand-in is replaced AUTOMATICALLY when the real one exists (see load_tool_impls):

  get_codebook      (B)  skills/ai-disclosure-labeling/SKILL.md, or agent/codebook.py: get_codebook() -> str
  classify_passage  (C)  agent/classify.py: classify_passage(passage_text, codebook, retry=False, context=None) -> dict
                          with keys category, framing, specificity, evidence_quote, rationale, model.
                          context = {section, firm_id, fiscal_year, passage_id, focus_text}: label the
                          FOCUS sentence (the AI mention); passage_text is it plus one sentence each side.
  verify_quote      (C)  agent/verify.py:   verify_quote(quote, filing_text) -> bool
  score_firm        (D)  part4/__init__.py (or part4/score.py): score_firm(firm_id, labels_csv) -> dict

The stand-in classifier is KEYWORD RULES, not an LLM. Its labels are only for testing the
pipeline - never report them as results. Its category is always "UNCATEGORIZED" because the
C00-C12 taxonomy belongs to B and C.
"""
from __future__ import annotations

import importlib
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "ai-disclosure-labeling" / "SKILL.md"
STANDIN_MODEL = "stand-in keyword rules v0 (not an LLM)"

# ------------------------------------------------------------------ get_codebook (B)
STANDIN_CODEBOOK = """STAND-IN CODEBOOK (replace with B's skills/ai-disclosure-labeling/SKILL.md)
Framing:
- use  = the firm says an AI system is deployed now ("we use", "we deployed", "has reduced").
- plan = intention or investment not yet deployed ("we plan to", "we will", "exploring", "piloting").
- talk = general statements, risks, regulation, or industry trends with no claim of the firm's own use.
Specificity 1-5: 1 vague; 2 names a use area; 3 names a tool/project as deployed; 4 gives scale;
5 gives a measured outcome.
Category: C00 = false positive (not about AI); C01-C12 per taxonomy v1.0 (owned by B)."""


def get_codebook_standin() -> str:
    if SKILL.exists():
        return SKILL.read_text(encoding="utf-8")
    return STANDIN_CODEBOOK


# ------------------------------------------------------------------ classify_passage (C)
_SENT = re.compile(r"(?<=[\.\!\?])\s+(?=[A-Z\(\"“0-9])")
_AI = re.compile(r"artificial[\s-]intelligence|\bA\.?I\.?\b|\bGenAI\b|machine[\s-]learning|large language model|"
                 r"\bLLMs?\b|generative|chat\s?bot|virtual assistant|copilot|agentic|robo[\s-]?advis", re.I)
_USE = re.compile(r"\b(we|our)\b.{0,80}\b(use[sd]?|using|utiliz\w+|deploy\w*|launch\w*|implement\w*|rolled out|"
                  r"introduc\w+|leverag\w+|powered by|built|apply|applies|applied)\b", re.I)
_PLAN = re.compile(r"\b(will|plans?(ned)? to|intend\w*|expect\w*|aim\w*|seek\w*|explor\w+|pilot\w*|"
                   r"investing in|continue to invest|future)\b", re.I)
_DONE = re.compile(r"\b(deployed|launched|rolled out|implemented|introduced|reduced|saved)\b", re.I)
_RISKY = re.compile(r"\b(may|could|might|risks?|uncertaint\w*|regulat\w+|adverse\w*)\b", re.I)
_NAMED = re.compile(r"[®™]|\b[A-Z][a-z]+[A-Z]\w+\b|\"[A-Z][^\"]{1,30}\"|“[A-Z][^”]{1,30}”")
_NUMBER = re.compile(r"\d")
_OUTCOME = re.compile(r"\b(reduc\w+|sav\w+|improv\w+|increas\w+|efficienc\w+|fewer|faster)\b", re.I)


def classify_passage_standin(passage_text: str, codebook: str = "", retry: bool = False,
                             context: dict | None = None) -> dict:
    """Rule-based labels with the same output fields as C's LLM classifier."""
    section = (context or {}).get("section", "")
    focus = ((context or {}).get("focus_text") or "").strip()
    sentences = [s.strip() for s in _SENT.split(passage_text) if s.strip()]
    quote = focus or next((s for s in sentences if _AI.search(s)), sentences[0] if sentences else passage_text[:200])
    if not _AI.search(quote):
        framing, why = "talk", "no AI term found"
        return {"category": "C00", "framing": framing, "specificity": 1, "evidence_quote": quote,
                "rationale": why, "model": STANDIN_MODEL}
    if "Risk Factors" in section or (_RISKY.search(quote) and not _USE.search(quote)):
        framing, why = "talk", "risk or general statement"
    elif _PLAN.search(quote) and not _DONE.search(quote):
        framing, why = "plan", "future or intention wording"
    elif _USE.search(quote):
        framing, why = "use", "first-person deployment verb"
    else:
        framing, why = "talk", "no deployment or plan wording"
    spec = 1 + bool(_NAMED.search(quote)) + bool(_NUMBER.search(quote)) + (framing == "use") \
        + bool(_OUTCOME.search(quote) and _NUMBER.search(quote))
    return {"category": "UNCATEGORIZED", "framing": framing, "specificity": min(spec, 5),
            "evidence_quote": quote, "rationale": f"stand-in rules: {why}", "model": STANDIN_MODEL}


# ------------------------------------------------------------------ verify_quote (C)
def _normalize(s: str) -> str:
    s = (s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
          .replace("–", "-").replace("—", "-").replace("­", "").replace("\xa0", " "))
    s = re.sub(r"(\w)-\s+(\w)", r"\1\2", s)          # line-break hyphens: "infor- mation"
    return re.sub(r"\s+", " ", s).strip()


def verify_quote_standin(quote: str, filing_text: str) -> bool:
    """True if the quote appears word for word in the filing (after spacing/hyphen clean-up)."""
    q = _normalize(quote)
    return len(q) >= 20 and q in _normalize(filing_text)


# ------------------------------------------------------------------ score_firm (D)
WEIGHTS = {"use": 1.0, "plan": 0.5, "talk": 0.1}


def score_firm_standin(firm_id: str, labels: list[dict]) -> dict:
    """Per fiscal year: mentions-only count vs a simple use-weighted score (stand-in for Part 4)."""
    years: dict[str, dict] = {}
    for lab in labels:
        if not lab["passage_id"].startswith(firm_id + "_FY"):
            continue
        fy = lab["passage_id"].split("_FY")[1][:4]
        y = years.setdefault(fy, {"mentions": 0, "verified": 0, "false_positive": 0, "use": 0, "plan": 0,
                                  "talk": 0, "use_weighted": 0.0, "specificity_sum": 0})
        y["mentions"] += 1
        if lab.get("category") == "C00":
            y["false_positive"] += 1
            continue
        if str(lab.get("quote_verified")).lower() != "true":
            continue
        y["verified"] += 1
        y[lab["framing"]] += 1
        spec = int(lab.get("specificity") or 1)
        y["specificity_sum"] += spec
        y["use_weighted"] += WEIGHTS.get(lab["framing"], 0) * spec / 5
    for y in years.values():
        y["mean_specificity"] = round(y.pop("specificity_sum") / y["verified"], 2) if y["verified"] else None
        y["use_weighted"] = round(y["use_weighted"], 2)
    return {"firm_id": firm_id, "method": "STAND-IN (replace with Person D's Part 4 score_firm)",
            "by_fiscal_year": dict(sorted(years.items()))}


# ------------------------------------------------------------------ pick real or stand-in
def _try(module: str, name: str):
    if os.environ.get("AGENT_STANDINS") == "1":      # tests / offline demos: force the stand-ins
        return None
    try:
        if str(ROOT) not in sys.path:
            sys.path.insert(0, str(ROOT))
        return getattr(importlib.import_module(module), name)
    except (ImportError, AttributeError):
        return None


def load_tool_impls() -> dict:
    """{name: (function, 'real' | 'stand-in')} for the four teammate-owned tools."""
    impl = {}
    f = _try("agent.codebook", "get_codebook")
    impl["get_codebook"] = (f, "real") if f else (get_codebook_standin, "real (SKILL.md)" if SKILL.exists() else "stand-in")
    f = _try("agent.classify", "classify_passage")
    impl["classify_passage"] = (f, "real") if f else (classify_passage_standin, "stand-in")
    f = _try("agent.verify", "verify_quote")
    impl["verify_quote"] = (f, "real") if f else (verify_quote_standin, "stand-in")
    f = _try("part4", "score_firm") or _try("part4.score", "score_firm")
    impl["score_firm"] = (f, "real") if f else (score_firm_standin, "stand-in")
    return impl
