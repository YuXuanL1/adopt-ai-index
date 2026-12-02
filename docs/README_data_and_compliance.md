## Data sourcing and compliance

*Owner: Person A. Paste into the team README.*

**What we collect.** Annual reports (Form 10-K) for fiscal years 2021–2025 from 8 public
firms across 5 sectors: JPMorgan Chase, Bank of America, T. Rowe Price, BlackRock, Voya
Financial, Principal Financial, MetLife and Charles Schwab. That is one 10-K per firm per
year, 40 in total. All 8 file 10-Ks with December fiscal year-ends, so the years line up.
BlackRock's 10-Ks sit under two SEC IDs (CIK 1364742 through FY2023, 2012383 from FY2024,
after its 2024 holding-company change); our code searches both.

**Where it comes from.** Only SEC EDGAR, through SEC's official interfaces:
- `data.sec.gov/submissions/` (JSON list of each firm's filings)
- `www.sec.gov/Archives/edgar/data/` (the filed 10-K documents)

We read structured data from SEC's API instead of scraping web pages, as the assignment
requires where an API exists.

**How we stay within SEC's rules** ([SEC: Accessing EDGAR Data](https://www.sec.gov/os/accessing-edgar-data)).
SEC requires automated tools to declare who they are and caps traffic at 10 requests per
second. Our client (`src/polite_http.py`):
- sends a User-Agent with our team name and a shared team contact email on every request;
- stays at 5 requests per second across all SEC hosts, half the published limit;
- checks robots.txt before fetching a page;
- caches every file, so a filing is never downloaded twice;
- backs off when SEC signals overload (HTTP 403/429/5xx) and stops after 3 straight failures;
- logs every request to `outputs/compliance/` so the run can be audited.

**What we dropped, and why.**

| Source | Decision | Reason |
| --- | --- | --- |
| Earnings-call transcripts (Seeking Alpha, Motley Fool) | Not collected | Their terms ban robots, scraping and data mining |
| Press releases (PR Newswire) | Not collected | Terms ban scraping and using content to develop software or train AI |
| News (NewsAPI, Reuters, etc.) | Not collected | NewsAPI's free plan is for development only; news sites are paywalled and licensed for personal use |
| Company websites, incl. careers pages (job postings) | Not collected | Firm terms often ban automated copying (JPMorgan's do); dropped on instructor advice |
| Earnings 8-Ks, proxies, 10-Qs | Not used in this phase | Scope frozen to 10-Ks so firms and years are comparable |
| Private firms (Vanguard, Fidelity, TIAA) | Excluded | They file no 10-K |

**Using an AI model on the text.** The agent sends short passages from public 10-K filings
to Google's Gemini API (`gemini-3.5-flash-lite`) for planning and labelling; the code also
supports Claude, Groq and GitHub Models. Only public SEC text is sent: no personal,
confidential or client data.

### Protecting client data

- **No client data enters the system.** Every input is a public SEC filing. The client
  shared no internal documents, and none are needed.
- **The client is not identified.** We refer to her by role only (the author of a book
  chapter on AI in retirement), in the code, the README, the poster and the presentation.
- **Keys stay secret.** API keys and the EDGAR contact email live in a local `.env` file,
  which git ignores, and in the hosting service's secret settings for the app. They are
  never in code, logs or commits; `.env.example` holds placeholders only.
- **Little is stored.** Raw filings and extracted text stay out of git and can be
  re-downloaded from SEC at any time. The shared repository holds only derived data
  (passages, labels, scores) plus the filing IDs needed to trace each one to EDGAR.

### Simulated test data

The automated tests (`python -m pytest -q tests`) never touch SEC or a model API: they use
**synthetic 10-Ks** (`tests/fake_sec.py`) served from a fake cache, and a **fake model**
that returns scripted answers. This lets anyone check the tools without a key or a network,
and keeps test runs from adding load to SEC.

How we keep the synthetic data realistic and useful:
- **Same structure as real filings.** The fake 10-Ks copy the real layout: SEC's
  submissions JSON, accession-number folders, HTML with "Item 1 / 1A / 7" sections and a
  table of contents, five fiscal years, and long filler text, so the same parsing code runs.
- **Built around known hard cases.** Each fake filing includes one example of each:
  deployed use ("we deployed … to 200,000 employees"), a plan ("we plan to expand …"),
  risk-factor text, a false positive ("AIG"), and AI appearing in later years only, so
  trends can be checked. Tests also feed the agent an invented quote to confirm
  `verify_quote` rejects it, retries once and then flags it.
- **Known answers.** Because we wrote the fake text, we know exactly which sentences should
  be found and how each should be framed. The tests assert those exact results.
- **Checked against real data.** Every behaviour tested on synthetic data was confirmed on
  the real 40 10-Ks: 278 AI passages found, 278 quotes verified, 0 flagged, with spot-checks
  of JPMorgan's FY2025 labels against the codebook.

**Storage and attribution.** Raw filings and extracted text stay in the team's working
folders (excluded from git). The shared outputs are passages, labels and index scores. Every
label carries a quote that is checked word for word against the filing, plus the filing's
accession number, so any data point can be traced back to its source on EDGAR.

**Limits.** A 10-K says what a firm chooses to disclose; it is not proof of internal AI use.
Firms that write longer or more promotional filings can look more advanced. Sections are
detected from "Item N." headings, which some firms (JPMorgan, for example) do not use
consistently, so section tags are best-effort.
