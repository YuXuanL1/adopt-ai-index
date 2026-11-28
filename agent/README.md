# Agent (Person A) — how it works and how your tool plugs in

A pretrained LLM (Claude, via the Anthropic API's tool use) plans and calls 7 of our tools:

```
list_filings -> fetch_filing -> find_ai_passages -> get_codebook
  -> classify_passage (batches) -> verify_quote (failed: retry once, then flag)
  -> score_firm -> short report citing verified quotes
```

Our code only runs the tools the model asks for, logs every call to
`outputs/agent/runs/<run_id>/trace.jsonl`, and stops after `--max-steps` model turns.

## Run it

```bash
pip install -r requirements.txt
# .env (never commit): EDGAR_USER_AGENT=... and ONE model key, e.g. GEMINI_API_KEY=... (free)
python -m agent.agent --firm jpm                       # LLM agent, FY2021-2025
python -m agent.agent --request "Assess Voya's AI adoption"
python -m agent.agent --core                           # all 8 TP3 firms
python -m agent.agent --firm jpm --planner scripted    # no LLM: fixed order (tests, cached fallback)
python -m agent.agent --firm jpm --guardrails off      # for C's with-vs-without comparison
```

Model provider: set ONE key in `.env` and the agent uses it.

| Provider | Key in `.env` | Cost | Default model |
| --- | --- | --- | --- |
| Gemini (Google) | `GEMINI_API_KEY` | free tier (aistudio.google.com) | `gemini-3.8-flash` |
| Groq | `GROQ_API_KEY` | free tier (console.groq.com) | `llama-3.3-70b-versatile` |
| GitHub Models | `GITHUB_TOKEN` | free tier | `openai/gpt-4.1-mini` |
| Anthropic (Claude) | `ANTHROPIC_API_KEY` | paid | `claude-sonnet-5-5` |

Override with `--provider` / `--model` (or `AGENT_PROVIDER` / `AGENT_MODEL` in `.env`). Free tiers
limit requests per minute and per day; the client waits and retries on rate-limit errors. Check
your project's current limits and model names in the provider's console.
In Colab: `!python -m agent.agent --firm jpm` from the project folder.

## Outputs

| File | Who uses it |
| --- | --- |
| `outputs/part1/tenk_manifest.csv` | D (one row per 10-K: firm, fiscal year, accession, links) |
| `outputs/agent/ai_passages.csv` | B, C (one row per candidate passage; `focus_text` = the AI sentence) |
| `outputs/agent/agent_labels.csv` | D, E (the shared labels format, section 6 of the plan) |
| `outputs/agent/runs/<id>/trace.jsonl` | E (live demo), everyone (what the agent did) |
| `outputs/agent/runs/<id>/report.md`, `summary.json` | the agent's report and run counts |

`agent_labels.csv` columns: `passage_id, category, framing, specificity, evidence_quote,
quote_verified, rationale, model, guardrails`. Rows are keyed by passage_id + guardrails,
so guardrails-on and -off runs sit side by side.

## Plugging in your tool (no changes to agent code needed)

Until your file exists, a clearly labelled **stand-in** runs. The trace's `start` event and
`summary.json` (`tool_impls`) say which version ran — check it before reporting results.

| Tool | Owner | Add this file | Function signature |
| --- | --- | --- | --- |
| get_codebook | B | `skills/ai-disclosure-labeling/SKILL.md` (used as-is), or `agent/codebook.py` | `get_codebook() -> str` |
| classify_passage | C | `agent/classify.py` (**done** — wraps C's `src/part3_*.py`) | `classify_passage(passage_text, codebook, retry=False, context=None) -> dict` |
| verify_quote | C | `agent/verify.py` (**done** — wraps C's `src/part3_verify_quote.py`) | `verify_quote(quote, filing_text) -> bool` |
| score_firm | D | `part4/__init__.py` or `part4/score.py` | `score_firm(firm_id, labels_csv_path) -> dict` |

**classify_passage** returns `category` (C00–C12), `framing` (talk|plan|use), `specificity`
(1–5), `evidence_quote`, `rationale`, `model`. `context` holds `section`, `firm_id`,
`fiscal_year`, `passage_id` and **`focus_text`**: label the focus sentence (the AI mention);
`passage_text` is that sentence plus one sentence either side. `retry=True` means the last
quote failed verification — copy the quote exactly from `passage_text`.

Guardrails the agent loop enforces (when `--guardrails on`):
- **verify_quote** on every label; failed quotes are re-classified once, then flagged
  `quote_verified=false`. Labels the agent forgot to verify are checked by code afterwards
  (`checked_by_code_not_agent` in `summary.json`).
- **Fixed label set**: a category outside C00–C12, framing outside talk/plan/use, or
  specificity outside 1–5 makes the label invalid (`quote_verified=false`).
- **Codebook in the prompt**: get_codebook is available and its text goes to the classifier.

With `--guardrails off`, get_codebook and verify_quote are removed from the agent's tools and
the label set is not enforced; code still checks every quote afterwards so C can report how
many were not verbatim.

### Person C's classifier (in use)

`agent/classify.py` hands each passage to C's code, unchanged (copied from the `c-metric`
branch): with guardrails on, `classify_agent_passage` (v1.0 SKILL.md prompt, strict JSON
schema, allowed category/framing pairs, quote checked against the **full filing**, one
feedback retry, then flagged); with guardrails off, C's baseline prompt from
`part3_evaluate_guardrails_off.py` (no codebook, no schema, no retry). A passage C's code
cannot label gets `category=UNCATEGORIZED` with the reason in `rationale`, so it is flagged
rather than crashing the run. Settings (`.env`): `AGENT_PROVIDER`, `CLASSIFIER_MODEL`
(default: `AGENT_MODEL`, else `gemini-3.5-flash-lite`), `CLASSIFIER_MIN_GAP` (seconds
between classifier calls, e.g. 4 on Gemini's free tier). `AGENT_STANDINS=1` forces the
stand-ins (the tests do this).

**The stand-in classifier is keyword rules, not an LLM.** Its category is always
`UNCATEGORIZED`. Never report stand-in labels as results.

## For E (the app)

```python
from agent.agent import run_agent, AnthropicPlanner
summary = run_agent("jpm", planner=AnthropicPlanner(), fy_start=2025, fy_end=2025,
                    on_event=lambda e: show(e))   # e["type"]: start | tool_call | tool_result | model_text | finish
```

One fiscal year = one filing, which keeps the live demo short (time it on the real data). Every event is
also in the run's `trace.jsonl`, so a cached run can be replayed if the live one fails.
