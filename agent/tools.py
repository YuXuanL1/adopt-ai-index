"""The agent's tools (Person A): list_filings, fetch_filing, find_ai_passages.

Each tool is a plain Python function with a docstring, plus an input schema in TOOL_SPECS
that the LLM reads. Tools return small JSON-able summaries; big things (a 10-K's full
text, a passage's full text) stay on disk and are referred to by accession / passage_id,
so the model's context stays small.

Files written
  data/text/<accession>.txt           plain text of each 10-K (cached)
  data/passages/<accession>.json      candidate AI passages for one 10-K (cached)
  outputs/agent/ai_passages.csv       every passage found so far, all firms (for Part 3/4)
"""
from __future__ import annotations

import csv
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from config import DATA, OUTPUTS, RAW_EDGAR  # noqa: E402
from edgar import Filing, all_filings, ciks, get_submissions, select_annual  # noqa: E402
from text_utils import html_to_text  # noqa: E402

TEXT_DIR = DATA / "text"
PASSAGE_DIR = DATA / "passages"
AGENT_OUT = OUTPUTS / "agent"
PASSAGES_CSV = AGENT_OUT / "ai_passages.csv"


# ------------------------------------------------------------------ shared run state
@dataclass
class ToolContext:
    """What the tools share during one agent run."""
    session: object                                   # PoliteSession
    filings: dict[str, dict] = field(default_factory=dict)   # accession -> filing info
    passages: dict[str, dict] = field(default_factory=dict)  # passage_id -> passage
    labels: dict[str, dict] = field(default_factory=dict)    # passage_id -> label (classify_passage)
    codebook: str = ""
    guardrails: bool = True


def _firms() -> dict[str, dict]:
    with open(DATA / "firms.csv", newline="", encoding="utf-8") as fh:
        return {r["firm_id"]: r for r in csv.DictReader(fh)}


# ------------------------------------------------------------------ tool 1: list_filings
def list_filings(ctx: ToolContext, firm_id: str, fy_start: int = 2021, fy_end: int = 2025) -> dict:
    """List a firm's annual reports (Form 10-K) on SEC EDGAR, one per fiscal year.

    Searches every CIK the firm has filed under (BlackRock has two), keeps the original
    10-K for each fiscal year (amendments ignored) and reports any missing years.
    """
    firms = _firms()
    if firm_id not in firms:
        return {"error": f"unknown firm_id '{firm_id}'", "known_firm_ids": sorted(firms)}
    firm = firms[firm_id]
    found: list[Filing] = []
    seen = set()
    from datetime import date
    for cik in ciks(firm["cik"]):
        sub = get_submissions(ctx.session, cik)
        for f in all_filings(ctx.session, sub, since=date(fy_start, 1, 1)):
            if f.accession not in seen:
                seen.add(f.accession)
                found.append(f)
    by_year = select_annual(found, fy_start, fy_end)
    rows = []
    for fy, f in sorted(by_year.items()):
        info = {"accession": f.accession, "firm_id": firm_id, "fiscal_year": fy, "form": f.form,
                "filing_date": f.filing_date, "cik": f.cik, "primary_doc": f.primary_doc,
                "doc_url": f.doc_url}
        ctx.filings[f.accession] = info
        rows.append({k: info[k] for k in ("accession", "fiscal_year", "filing_date", "form")})
    missing = [fy for fy in range(fy_start, fy_end + 1) if fy not in by_year]
    return {"firm_id": firm_id, "firm_name": firm["name"], "filings": rows, "missing_fiscal_years": missing}


# ------------------------------------------------------------------ tool 2: fetch_filing
_ITEM = re.compile(r"\bitem\s*(1a|1b|1c|1|2|3|4|5|6|7a|7|8|9a|9b|9c|9|10|11|12|13|14|15|16)\s*[\.\:\-–—]",
                   re.I)
SECTION_NAMES = {"1": "Item 1 Business", "1a": "Item 1A Risk Factors", "1b": "Item 1B Unresolved Staff Comments",
                 "1c": "Item 1C Cybersecurity", "7": "Item 7 MD&A", "7a": "Item 7A Market Risk",
                 "8": "Item 8 Financial Statements", "9a": "Item 9A Controls"}


def filing_text(ctx: ToolContext, accession: str) -> str:
    """Plain text of a 10-K, downloaded once and cached in data/text/ (used by other tools too)."""
    path = TEXT_DIR / f"{accession}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8")
    info = ctx.filings.get(accession) or _from_manifest(accession)
    if not info:
        raise KeyError(f"unknown accession {accession}: call list_filings for the firm first")
    ctx.filings[accession] = info
    local = (RAW_EDGAR / info["firm_id"] / f"FY{info['fiscal_year']}" / f"10-K_{accession}" / info["primary_doc"])
    html = local.read_bytes() if local.exists() else ctx.session.get(info["doc_url"])
    text = html_to_text(html)
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return text


def _from_manifest(accession: str) -> dict | None:
    """Fall back to Part 1's tenk_manifest.csv when list_filings wasn't called this run."""
    man = OUTPUTS / "part1" / "tenk_manifest.csv"
    if not man.exists():
        return None
    for r in csv.DictReader(open(man, newline="", encoding="utf-8")):
        if r["accession"] == accession:
            return {"accession": accession, "firm_id": r["firm_id"], "fiscal_year": int(r["fiscal_year"]),
                    "form": r["form"], "filing_date": r["filing_date"], "cik": r["cik"],
                    "primary_doc": r["primary_doc"], "doc_url": r["doc_url"]}
    return None


def section_starts(text: str) -> list[tuple[int, str]]:
    """(character offset, section name) for every 'Item N.' heading found."""
    return [(m.start(), SECTION_NAMES.get(m.group(1).lower(), f"Item {m.group(1).upper()}"))
            for m in _ITEM.finditer(text)]


def fetch_filing(ctx: ToolContext, accession: str) -> dict:
    """Download one 10-K (cached), convert it to plain text and report its size and sections.

    The full text is NOT returned to the model; other tools read it by accession.
    """
    text = filing_text(ctx, accession)
    info = ctx.filings[accession]
    sections = sorted({name for _, name in section_starts(text)})
    return {"accession": accession, "firm_id": info["firm_id"], "fiscal_year": info["fiscal_year"],
            "characters": len(text), "words": len(text.split()), "sections_found": sections,
            "doc_url": info["doc_url"]}


# ------------------------------------------------------------------ tool 3: find_ai_passages
def load_terms(path: Path = DATA / "ai_terms.txt") -> list[re.Pattern]:
    pats = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("(?-i)"):
            pats.append(re.compile(line[5:]))
        else:
            pats.append(re.compile(line, re.I))
    return pats


_BOUNDARY = re.compile(r"(?<=[\.\!\?])\s+(?=[A-Z\(\"“0-9])")


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Character spans of sentences (simple rule-based splitter)."""
    spans, start = [], 0
    for m in _BOUNDARY.finditer(text):
        spans.append((start, m.start()))
        start = m.end()
    spans.append((start, len(text)))
    return [(a, b) for a, b in spans if b > a]


def extract_passages(text: str, firm_id: str, fiscal_year: int, accession: str,
                     terms: list[re.Pattern] | None = None, context: int = 1,
                     max_chars: int = 1500, focus_max: int = 600) -> list[dict]:
    """Candidate AI passages: ONE PASSAGE PER SENTENCE that matches an AI term.

    focus_text = that sentence (the thing to label); text = the sentence plus `context`
    sentences either side, so the classifier can read around it. Neighbouring AI sentences
    get their own passages (their context overlaps), so three claims in a row are three labels,
    not one. Both fields are exact slices of the filing text, so quotes verify word for word.
    """
    terms = terms or load_terms()
    spans = sentence_spans(text)
    heads = section_starts(text)
    out = []
    for i, (fa, fb) in enumerate(spans):
        sentence = text[fa:fb]
        first = min((m.start() for t in terms for m in [t.search(sentence)] if m), default=None)
        if first is None:
            continue
        if fb - fa > focus_max:                     # a huge "sentence" (often a table row run): clip
            fa = max(fa, fa + first - focus_max // 2)
            fb = min(fb, fa + focus_max)
        lo, hi = max(0, i - context), min(len(spans) - 1, i + context)
        a, b = min(spans[lo][0], fa), max(spans[hi][1], fb)
        a, b = max(a, fb - max_chars), min(b, fa + max_chars)
        chunk = text[a:b]
        focus = text[fa:fb]
        section = next((name for pos, name in reversed(heads) if pos <= fa), "Front matter")
        matched = sorted({m.group(0).strip() for t in terms for m in t.finditer(focus)}, key=str.lower)
        n = len(out) + 1
        out.append({"passage_id": f"{firm_id}_FY{fiscal_year}_{n:03d}", "firm_id": firm_id,
                    "fiscal_year": fiscal_year, "accession": accession, "section": section,
                    "char_start": a, "char_end": b, "focus_start": fa, "focus_end": fb,
                    "matched_terms": "; ".join(matched), "focus_text": focus, "text": chunk})
    return out


def _write_passages_csv(new: list[dict]) -> None:
    """Merge into outputs/agent/ai_passages.csv, replacing rows for the same accession."""
    AGENT_OUT.mkdir(parents=True, exist_ok=True)
    rows = []
    if PASSAGES_CSV.exists():
        acc = {p["accession"] for p in new}
        rows = [r for r in csv.DictReader(open(PASSAGES_CSV, newline="", encoding="utf-8"))
                if r["accession"] not in acc]
    rows += new
    fields = ["passage_id", "firm_id", "fiscal_year", "accession", "section", "char_start", "char_end",
              "focus_start", "focus_end", "matched_terms", "focus_text", "text"]
    with open(PASSAGES_CSV, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["passage_id"]))


def find_ai_passages(ctx: ToolContext, accession: str, offset: int = 0, limit: int = 40) -> dict:
    """Find candidate AI passages in one 10-K and return a page of them (id, section, terms,
    a short preview). Full passage text is kept for classify_passage."""
    cache = PASSAGE_DIR / f"{accession}.json"
    if cache.exists():
        passages = json.loads(cache.read_text(encoding="utf-8"))
    else:
        text = filing_text(ctx, accession)
        info = ctx.filings[accession]
        passages = extract_passages(text, info["firm_id"], info["fiscal_year"], accession)
        PASSAGE_DIR.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(passages), encoding="utf-8")
        _write_passages_csv(passages)
    for p in passages:
        ctx.passages[p["passage_id"]] = p
    page = passages[offset:offset + limit]
    sections: dict[str, int] = {}
    for p in passages:
        sections[p["section"]] = sections.get(p["section"], 0) + 1
    return {"accession": accession, "total_passages": len(passages), "by_section": sections,
            "offset": offset, "returned": len(page),
            "next_offset": offset + len(page) if offset + len(page) < len(passages) else None,
            "passages": [{"passage_id": p["passage_id"], "section": p["section"],
                          "matched_terms": p["matched_terms"], "preview": p["focus_text"][:160]} for p in page]}


# ------------------------------------------------------------------ schemas the LLM reads
TOOL_SPECS = {
    "list_filings": {
        "description": ("List a firm's annual reports (Form 10-K) on SEC EDGAR, one per fiscal year, "
                        "with accession numbers. Call this first for a firm. Reports missing years."),
        "input_schema": {"type": "object", "properties": {
            "firm_id": {"type": "string", "description": "Firm id from the project firm list, e.g. 'jpm', 'voya'."},
            "fy_start": {"type": "integer", "description": "First fiscal year (default 2021)."},
            "fy_end": {"type": "integer", "description": "Last fiscal year (default 2025)."}},
            "required": ["firm_id"]}},
    "fetch_filing": {
        "description": ("Download one 10-K by accession number (cached) and convert it to text. Returns "
                        "its size and the 10-K sections found, not the text itself."),
        "input_schema": {"type": "object", "properties": {
            "accession": {"type": "string", "description": "Accession number from list_filings, e.g. 0000019617-25-000270."}},
            "required": ["accession"]}},
    "find_ai_passages": {
        "description": ("Find candidate passages that mention AI in one fetched 10-K: one passage per sentence that "
                        "matches an AI term (the focus sentence), with one sentence of context each side. Returns passage ids with section, matched terms and a "
                        "short preview, a page at a time; use next_offset to page. Many matches are false "
                        "positives - the classifier decides."),
        "input_schema": {"type": "object", "properties": {
            "accession": {"type": "string", "description": "Accession number of a fetched 10-K."},
            "offset": {"type": "integer", "description": "Index of the first passage to return (default 0)."},
            "limit": {"type": "integer", "description": "How many passages to return (default 40, max 100)."}},
            "required": ["accession"]}},
}

TOOLS = {"list_filings": list_filings, "fetch_filing": fetch_filing, "find_ai_passages": find_ai_passages}
