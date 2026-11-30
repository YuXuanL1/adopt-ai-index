# Ask the agent (free-text app)

Type a question in plain English. The agent **decides how to answer** and the page shows every step
as it happens:

- **Questions about scores, rankings, trends or reasons** ("Why does Bank of America score 0?",
  "Compare JPMorgan and Schwab"): the agent reads the team's published, verified results
  (`lookup_published_results`, Part 4's `out_10k/`) and answers in seconds.
- **Requests for a fresh analysis** ("Run a fresh analysis of T. Rowe Price's FY2025 10-K"): the agent
  runs the full workflow with Person A's tools: list → fetch → find AI sentences → codebook →
  label → verify quotes (retry once) → score.
- **Guardrails off**: no codebook, no quote checks and no shortcut to the verified results, so the
  answer comes from fresh, unguarded labels. This is Person C's with-vs-without comparison, live.

The agent loop, tools, classifier and index are the team's existing code. `app/agent_bridge.py`
adds the 8th tool, the question-answering prompt and safe file handling (a live run never changes
the official `outputs/agent/` files: they are backed up and restored, and each run's own labels
are kept in its run folder).

## Run it on your laptop

```bash
pip install -r requirements.txt
# .env needs EDGAR_USER_AGENT=... and one model key (e.g. GEMINI_API_KEY=...) for live runs
uvicorn app.server:app --port 8000
```
Open http://localhost:8000. Without a key, only cached replays work.

If a live run stops with "overloaded" or "limit reached", the model's free tier is busy: add a
lighter model to `.env` (e.g. `AGENT_MODEL=gemini-3.5-flash-lite`) and restart. The app gives up
on a model reply after about a minute (2 retries) instead of hanging, and restores the official
label files on start-up if a run was stopped with Ctrl+C.

## Record replays for the demo

Every **live run that finishes** is saved to `app/replays/` and appears under **Cached replay**.
Before the presentation, run 3–4 good questions live (guardrails on, plus one with guardrails off),
delete any you don't want, and commit the folder:

```bash
git add app/replays
git commit -m "Demo replays"
git push
```
A replay plays back a real run with its real pacing (gaps capped at 1.5 s), so the demo works even
if the Wi-Fi or the model's free tier fails.

## Put it online (Render, free)

1. render.com → **New** → **Web Service** → connect the GitHub repo.
2. **Build command:** `pip install -r requirements.txt`
   **Start command:** `uvicorn app.server:app --host 0.0.0.0 --port $PORT`
3. **Environment** → add `GEMINI_API_KEY` (or another provider's key) and `EDGAR_USER_AGENT`.
   Keys go here, never in the code.
4. Deploy. The free tier sleeps when idle: open the link a minute before presenting.

Any Python host works the same way (Railway, Hugging Face Spaces, Fly.io).

## For Person E: adding it to the dashboard

Host this app first (above). Then pick one:

1. **Link**: the dashboard's "Ask the agent" tab opens `https://<your-app>.onrender.com`.
2. **Embed**: put it inside the dashboard page:
   ```html
   <iframe src="https://<your-app>.onrender.com" style="width:100%;height:900px;border:0"></iframe>
   ```
3. **Native**: the dashboard's own page calls the API below and draws the steps in its own design.
   Add the dashboard's address to the app's environment on Render, e.g.
   `ALLOWED_ORIGINS=https://our-dashboard.vercel.app` (comma-separate several), so the browser
   lets the dashboard call it. Minimal example:
   ```js
   const res = await fetch("https://<your-app>.onrender.com/api/ask", {
     method: "POST", headers: {"Content-Type": "application/json"},
     body: JSON.stringify({question, mode: "live", guardrails: true})});
   const reader = res.body.getReader(), dec = new TextDecoder(); let buf = "";
   for (;;) {
     const {value, done} = await reader.read(); if (done) break;
     buf += dec.decode(value, {stream: true});
     let i; while ((i = buf.indexOf("\n\n")) >= 0) {
       const line = buf.slice(0, i); buf = buf.slice(i + 2);
       if (line.startsWith("data: ")) showStep(JSON.parse(line.slice(6)));   // your rendering
     }
   }
   ```
   Use `fetch` as above, not `EventSource` (the request is a POST).

## API

| Endpoint | Returns |
|---|---|
| `GET /api/status` | `live_available`, `provider`, `reason`, plain-English tool names |
| `GET /api/examples` | example questions |
| `GET /api/replays` | recorded runs: `id`, `question`, `guardrails`, `model`, `recorded` |
| `GET /api/results` | Part 4's `dashboard_data.json` |
| `POST /api/ask` | a stream of events (`text/event-stream`) |

`POST /api/ask` body: `{"question": "...", "mode": "live" | "replay", "guardrails": true, "replay_id": "..."}`.
Each message is `data: {json}`. Event types: `replay_meta`, `status` (a short progress line), `start` (model, tools), `tool_call`
(`tool`, `label`, `input`), `tool_result` (`tool`, `label`, `summary`, `seconds`, `result`),
`model_text` (the last one is the answer), `model_error`, `error`, `finish` (counts), `done`.
`app/static/index.html` is a working example of reading the stream with `fetch`.

## Tests

`python -m pytest -q tests/test_app.py`: a fake model stands in for the LLM. The tests check the
agent's choice of tools with guardrails on and off, that the official files are unchanged after
a run, one live run at a time, error handling, replays, and the HTTP stream.
