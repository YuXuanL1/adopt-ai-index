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
to the Anthropic API for labelling. The filings are public records, and no personal or
confidential data is involved. The API key is kept in a local `.env` file (or Streamlit
secrets in the hosted app) and is never committed to the repository.

**Storage and attribution.** Raw filings and extracted text stay in the team's working
folders (excluded from git). The shared outputs are passages, labels and index scores. Every
label carries a quote that is checked word for word against the filing, plus the filing's
accession number, so any data point can be traced back to its source on EDGAR.

**Limits.** A 10-K says what a firm chooses to disclose; it is not proof of internal AI use.
Firms that write longer or more promotional filings can look more advanced. Sections are
detected from "Item N." headings, which some firms (JPMorgan, for example) do not use
consistently, so section tags are best-effort.
