"""Bridge between the website and Person A's agent: free-text questions, streamed steps.

The agent loop, tools, classifier and index are the team's existing code (agent/, part4/).
This file adds three things for the app, without editing them:

1. lookup_published_results: an 8th tool that reads Part 4's published, already-verified
   results. The model now DECIDES how to answer: read the verified results (fast, free) for
   questions about scores, rankings and reasons, or run the full filing workflow
   (list -> fetch -> find -> label -> verify -> score) when the user asks for a fresh analysis.
2. A question-answering system prompt with that choice and the evidence rules.
3. Safe output handling: a live run writes labels into outputs/agent/ while it works (that is
   how score_firm sees them). The official labels and passages are backed up first and restored
   afterwards; the run's own files are kept in its run folder. One live run at a time.
"""
from __future__ import annotations

import csv
import json
import os
import re
import shutil
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import agent.agent as A
from agent.tools import AGENT_OUT, PASSAGES_CSV, _firms

ROOT = Path(__file__).resolve().parent.parent
PART4_OUT = ROOT / "part4" / "out_10k"
REPLAYS = Path(__file__).resolve().parent / "replays"
OFFICIAL_FILES = [A.LABELS_CSV, PASSAGES_CSV]
MAX_QUESTION_CHARS = 400
MODEL_TIMEOUT_S = 60        # one model reply; free tiers can stall
MODEL_RETRIES = 2           # the agent's own setting (8) can hang a demo for many minutes
_LIVE_LOCK = threading.Lock()

# Plain-English names for the UI (the trace keeps the real tool names).
TOOL_LABELS = {
    "lookup_published_results": "Read the team's verified index results",
    "list_filings": "Find the firm's annual reports (10-Ks)",
    "fetch_filing": "Download and read a 10-K",
    "find_ai_passages": "Find sentences that mention AI",
    "get_codebook": "Load the labelling rules (guardrail)",
    "classify_passage": "Label each sentence: talk, plan or use",
    "verify_quote": "Check each quote word for word in the filing (guardrail)",
    "score_firm": "Compute the AI Adoption Index",
}

EXAMPLES = [
    "Which firm describes the most actual AI use in FY2025?",
    "Why does Bank of America score 0 even though it mentions AI a lot?",
    "Compare JPMorgan and Charles Schwab.",
    "How has AI talk changed since ChatGPT across the 8 firms?",
    "Run a fresh analysis of T. Rowe Price's FY2025 10-K.",
]

# ----------------------------------------------------------------------------- system prompts
APP_SYSTEM = """You are an analyst agent for an AI Adoption Index of financial firms. The index measures
how firms DISCLOSE AI use in their annual reports (SEC Form 10-K), not proof of internal AI use.
Answer the user's question using only the tools. Firm ids: {firm_list}. Fiscal years {fy_start}-{fy_end}.

Decide how to answer:
A. Questions about scores, rankings, trends, sectors, comparisons or why a firm scores what it does:
   call lookup_published_results once, for only the firms you need, and answer from it.
B. Requests to analyse or re-check filings ("run", "analyse", "fresh", "check the FY2025 10-K"), or
   questions the published results cannot answer: run the work plan, only for the firms and fiscal
   years the user asks about:
   1. list_filings for the firm.
   2. For each 10-K needed: fetch_filing, then find_ai_passages (page with next_offset until all are seen).
   3. get_codebook once.
   4. classify_passage until every passage of those 10-Ks is labelled (accession= takes the next batch).
   5. verify_quote for each 10-K. Failed passages: classify_passage again ONCE with retry=true, then
      verify_quote those ids again.
   6. score_firm.

Rules: quote only verified evidence (from verified labels or the published evidence) and cite each
quote with its passage_id. Never invent numbers; if the data cannot answer, say so. The index counts only
business-use evidence (categories C01-C10, framed as plan or use); AI risk (C12), strategy (C11) and
text about other companies' AI (C00) never count. If the request is not about these firms' AI
disclosures, say briefly what you can help with and stop.
Finish with a direct answer in plain English, under 200 words, ending with one sentence saying this
measures disclosure, not proof of AI use. Be efficient: call tools, do not narrate between calls."""

# Guardrails off: no codebook, no quote check, and no shortcut to the verified results, so the
# answer comes from fresh unguarded labels (Person C's with-vs-without comparison, live).
APP_SYSTEM_NO_GUARDRAILS = """You are an analyst agent that assesses how financial firms disclose AI use in their annual
reports (SEC Form 10-K). Answer the user's question using only the tools. Firm ids: {firm_list}.
Fiscal years {fy_start}-{fy_end}.

For the firms and fiscal years the user asks about:
1. list_filings for the firm.
2. For each 10-K needed: fetch_filing, then find_ai_passages (page with next_offset until all are seen).
3. classify_passage until every passage of those 10-Ks is labelled (accession= takes the next batch).
4. score_firm.
Finish with a direct answer in plain English, under 200 words, citing passage_ids.
Be efficient: call tools, do not narrate between calls."""

LOOKUP_SPEC = {
    "description": (
        "Read the team's PUBLISHED, already-verified AI Adoption Index results (Part 4) for the given "
        "firms (default: all 8). Per fiscal year: the client-informed index (0-100), the mention score "
        "(0-100, how much the firm talks about AI), the number of AI sentences and what they are about "
        "(business use / strategy / risk / not the firm's AI; see year_columns), plus the verified business-use quotes "
        "behind every non-zero score. Fast and free: use it first for questions about scores, rankings, "
        "trends or reasons."),
    "input_schema": {"type": "object", "properties": {
        "firm_ids": {"type": "array", "items": {"type": "string"},
                     "description": "Firm ids, e.g. [\"jpm\", \"schw\"]. Omit for all 8 firms."}}},
}


# ----------------------------------------------------------------------------- the 8th tool
def _read_csv(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _num(v, nd=1):
    try:
        return round(float(v), nd)
    except (TypeError, ValueError):
        return None


def _mix_by_firm_year(labels_path: Path) -> dict:
    """What each firm-year's AI sentences are about, from the official guardrails-on labels."""
    mix: dict = {}
    if not labels_path.exists():
        return mix
    for r in _read_csv(labels_path):
        if r.get("guardrails", "on") != "on":
            continue
        m = re.match(r"(.+)_FY(\d{4})_", r["passage_id"])
        if not m:
            continue
        cat = str(r.get("category", ""))
        kind = ("risk" if cat == "C12" else "strategy" if cat == "C11" else "not_firm_ai" if cat == "C00"
                else "business_use" if re.fullmatch(r"C(0[1-9]|10)", cat) else "other")
        d = mix.setdefault((m.group(1), int(m.group(2))), {})
        d[kind] = d.get(kind, 0) + 1
    return mix


def lookup_published_results(firm_ids: list[str] | None = None, *, part4_out: Path = PART4_OUT,
                             labels_path: Path | None = None) -> dict:
    idx_path = part4_out / "firm_quarter_index.csv"
    if not idx_path.exists():
        return {"error": "published results not found (run part4/src/p4_from_agent.py first)"}
    firms = _firms()
    rows = _read_csv(idx_path)
    known = sorted({r["firm_id"] for r in rows})
    want = [f.lower().strip() for f in (firm_ids or known)]
    unknown = [f for f in want if f not in known]
    want = [f for f in want if f in known]
    mix = _mix_by_firm_year(labels_path or A.LABELS_CSV)
    ev_rows = _read_csv(part4_out / "evidence_library.csv") if (part4_out / "evidence_library.csv").exists() else []
    cols = ["fy", "index", "mention_score", "ai_sentences", "evidence_sentences",
            "about_business_use", "about_strategy", "about_risk", "about_not_firm_ai"]
    out = []
    for fid in want:
        years = []
        for r in sorted((r for r in rows if r["firm_id"] == fid), key=lambda r: int(r["fiscal_year"])):
            fy = int(r["fiscal_year"])
            m = mix.get((fid, fy), {})
            years.append([fy, _num(r["client_informed_index"]), _num(r["mention_score_all_ai"]),
                          int(float(r["all_ai_sentences"] or 0)), int(float(r["evidence_count"] or 0)),
                          m.get("business_use", 0), m.get("strategy", 0), m.get("risk", 0), m.get("not_firm_ai", 0)])
        evidence = [{"passage_id": e["evidence_id"], "fy": int(e["quarter"][2:]), "category": e["category_id"],
                     "stage": e["deployment_stage"], "quote": e["evidence_text"][:150]}
                    for e in ev_rows if e["firm_id"] == fid and str(e.get("eligible_adoption")).lower() == "true"]
        out.append({"firm_id": fid, "name": firms.get(fid, {}).get("name", fid),
                    "sectors": next((r["sector"] for r in rows if r["firm_id"] == fid), ""),
                    "years": years, "evidence": evidence})
    res = {"source": "part4/out_10k: published index from the team's 278 verified agent labels (guardrails on)",
           "method": ("index 0-100 = .30 deployment + .25 specificity + .20 breadth + .15 investment + "
                      ".10 mention density; only business-use evidence (C01-C10, plan/use, verified quote) counts; "
                      "investment not yet verified, so its weight is re-spread"),
           "year_columns": cols, "firms": out}
    if unknown:
        res["unknown_firm_ids"] = unknown
    return res


class AppToolBox(A.ToolBox):
    """Person A's 7 tools + lookup_published_results (guardrails on only)."""

    def specs(self) -> list[dict]:
        specs = super().specs()
        if self.guardrails:
            specs = [{"name": "lookup_published_results", **LOOKUP_SPEC}, *specs]
        return specs

    def _t_lookup_published_results(self, firm_ids=None) -> dict:
        if not self.guardrails:
            return {"error": "unknown tool lookup_published_results"}
        return lookup_published_results(firm_ids)


def friendly(ev: dict) -> dict:
    """Readable result line for the 8th tool (Person A's tools already have one)."""
    if ev.get("type") == "tool_result" and ev.get("tool") == "lookup_published_results" and not ev.get("is_error"):
        try:
            r = json.loads(ev.get("result") or "{}")
            firms = r.get("firms", [])
            n_ev = sum(len(f.get("evidence", [])) for f in firms)
            names = ", ".join(f["name"] for f in firms[:3]) + (f" +{len(firms) - 3} more" if len(firms) > 3 else "")
            ev = {**ev, "summary": f"Verified results for {len(firms)} firm(s) ({names}): "
                                   f"index and mentions FY2021-25, {n_ev} evidence quote(s)"}
        except (ValueError, KeyError, TypeError):
            pass
    return ev


# ----------------------------------------------------------------------------- status
def live_status() -> dict:
    """Can this server run the live agent? (a model key and the SEC contact line)."""
    provider = A.default_provider()
    key_var = "ANTHROPIC_API_KEY" if provider == "anthropic" else A.PROVIDERS.get(provider, (None, ""))[1]
    has_key = bool(key_var and os.environ.get(key_var))
    ua = os.environ.get("EDGAR_USER_AGENT", "")
    has_ua = "@" in ua and len(ua.split()) >= 2
    reason = "" if has_key and has_ua else (
        f"set {key_var or 'a model API key'} on the server" if not has_key else "set EDGAR_USER_AGENT on the server")
    return {"live_available": has_key and has_ua, "provider": provider, "reason": reason}


def clean_question(q: str) -> str:
    q = re.sub(r"\s+", " ", str(q or "")).strip()
    if not q:
        raise ValueError("Ask a question first.")
    if len(q) > MAX_QUESTION_CHARS:
        raise ValueError(f"Keep questions under {MAX_QUESTION_CHARS} characters.")
    return q


def recover_backups() -> list[str]:
    """Put the official files back if a live run was killed before it could (e.g. Ctrl+C)."""
    restored = []
    for f in OFFICIAL_FILES:
        b = f.with_suffix(f.suffix + ".app_backup")
        if b.exists():
            shutil.move(str(b), str(f))
            restored.append(f.name)
    return restored


def make_app_planner():
    """The agent's model, set up to fail within about a minute instead of retrying for many."""
    planner = A.make_planner(A.default_provider(), os.environ.get("AGENT_MODEL"))
    client = getattr(planner, "client", None)
    if client is not None and hasattr(client, "with_options"):
        planner.client = client.with_options(max_retries=MODEL_RETRIES, timeout=MODEL_TIMEOUT_S)
    return planner


def explain_model_error(msg: str) -> str:
    m = str(msg)
    if "503" in m or "overloaded" in m.lower() or "InternalServerError" in m:
        hint = "The model is overloaded right now. Try again, set AGENT_MODEL to a lighter model, or use a cached replay."
    elif "429" in m or "RateLimit" in m:
        hint = "The model's free-tier limit was reached. Wait a minute, or use a cached replay."
    elif "Timeout" in m or "timed out" in m.lower():
        hint = "The model did not reply in time. Try again or use a cached replay."
    elif "401" in m or "403" in m:
        hint = "The API key was rejected. Check the key on the server."
    elif "404" in m:
        hint = "Model not found. Check AGENT_MODEL."
    else:
        return m
    return f"{hint} ({m[:160]})"


# ----------------------------------------------------------------------------- live run
def run_question(question: str, guardrails: bool = True, on_event: Callable[[dict], None] | None = None,
                 planner=None, max_steps: int = 80, save_replay: bool = True) -> dict:
    """Run the agent on a free-text question; on_event gets every trace event as it happens."""
    question = clean_question(question)
    if not _LIVE_LOCK.acquire(blocking=False):
        raise RuntimeError("Another live run is in progress. Try again in a minute, or use a cached replay.")
    backups = {}
    events: list[dict] = []

    def emit(ev: dict) -> None:
        ev = friendly(ev)
        if ev.get("type") == "model_error":
            ev = {**ev, "error": explain_model_error(ev.get("error", ""))}
        events.append(ev)
        if on_event:
            on_event(ev)

    saved = (A.ToolBox, A.SYSTEM, A.SYSTEM_NO_GUARDRAILS)
    try:
        for f in OFFICIAL_FILES:
            if f.exists():
                backups[f] = f.with_suffix(f.suffix + ".app_backup")
                shutil.copy2(f, backups[f])
        A.ToolBox, A.SYSTEM, A.SYSTEM_NO_GUARDRAILS = AppToolBox, APP_SYSTEM, APP_SYSTEM_NO_GUARDRAILS
        if planner is None:
            planner = make_app_planner()
        emit({"type": "status", "text": f"Asking {getattr(planner, 'model', 'the model')} how to answer..."})
        try:
            summary = A.run_agent(None, question, planner=planner, max_steps=max_steps,
                                  guardrails=guardrails, on_event=emit)
        except BaseException as e:  # noqa: BLE001 - incl. SystemExit from a missing SEC contact line
            msg = str(e) or type(e).__name__
            emit({"type": "model_error", "error": msg})
            return {"stop_reason": f"error: {msg}", "events": len(events)}
        run_dir = Path(summary["run_dir"])
        for f in OFFICIAL_FILES:                     # keep the run's own files with the run
            if f.exists():
                shutil.copy2(f, run_dir / f.name)
        if save_replay and str(summary.get("stop_reason")) in ("end_turn", "stop") and events:
            save_replay_file(question, guardrails, events)
        return summary
    finally:
        A.ToolBox, A.SYSTEM, A.SYSTEM_NO_GUARDRAILS = saved
        for f, b in backups.items():                 # official files back exactly as they were
            shutil.move(str(b), str(f))
        for f in OFFICIAL_FILES:                     # a run that created a file that did not exist
            if f not in backups and f.exists():
                f.unlink()
        _LIVE_LOCK.release()


# ----------------------------------------------------------------------------- replays
def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:50] or "run"


def save_replay_file(question: str, guardrails: bool, events: list[dict], folder: Path | None = None) -> Path:
    folder = folder or REPLAYS
    folder.mkdir(parents=True, exist_ok=True)
    model = next((e.get("model") for e in events if e.get("type") == "start"), "")
    name = f"{datetime.now():%Y%m%d_%H%M%S}_{'g' if guardrails else 'nog'}_{_slug(question)}.jsonl"
    path = folder / name
    meta = {"type": "replay_meta", "question": question, "guardrails": guardrails, "model": model,
            "recorded": datetime.now().isoformat(timespec="seconds")}
    with open(path, "w", encoding="utf-8") as fh:
        for ev in [meta, *events]:
            fh.write(json.dumps(ev, default=str) + "\n")
    return path


def list_replays(folder: Path | None = None) -> list[dict]:
    folder = folder or REPLAYS
    out = []
    for p in sorted(folder.glob("*.jsonl"), reverse=True):
        try:
            meta = json.loads(p.open(encoding="utf-8").readline())
        except (OSError, json.JSONDecodeError):
            continue
        if meta.get("type") == "replay_meta":
            out.append({"id": p.stem, "question": meta["question"], "guardrails": meta.get("guardrails", True),
                        "model": meta.get("model", ""), "recorded": meta.get("recorded", "")})
    return out


def replay_events(replay_id: str, folder: Path | None = None, speed: float = 1.0, sleep=time.sleep):
    """Yield a recorded run's events with their original pacing, shortened for a demo."""
    folder = folder or REPLAYS
    if not re.fullmatch(r"[\w\-]+", replay_id or ""):
        raise FileNotFoundError(replay_id)
    path = folder / f"{replay_id}.jsonl"
    if not path.exists():
        raise FileNotFoundError(replay_id)
    events = [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]
    prev = None
    for ev in events:
        t = ev.get("time")
        if prev and t:
            try:
                gap = (datetime.fromisoformat(t) - datetime.fromisoformat(prev)).total_seconds()
            except ValueError:
                gap = 0.5
            sleep(min(max(gap, 0.35), 1.5) / max(speed, 0.1))
        prev = t or prev
        yield {**ev, "replay": True}
