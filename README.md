# AI Adoption Index: are financial firms using AI, or just talking about it?

**Live dashboard:** https://dream-iron-29788365.figma.site/ · **Ask the Agent app:** https://adopt-ai-index.onrender.com (free hosting sleeps when idle, so the first load can take a minute)

*CMU Introduction to AI, Fall 2026. Final deliverable, December 3, 2026.*

## Overview

Since ChatGPT, almost every financial firm says "AI" in its annual report. For an investor, analyst
or researcher, that raises one practical question: **which firms actually describe using AI in their
business, and which only mention it?** Regulators have already warned about "AI washing", where firms
overstate their AI use, so counting mentions isn't enough.

We built an **AI Adoption Index** for U.S. financial firms. An LLM agent reads every AI sentence
in each firm's 10-K annual report and labels it **talk, plan or use**. It must back each label with a
quote that is checked word for word against the filing. The firm-year score is built only from
verified **plan and use** evidence about business activities, not from how often AI is mentioned.

Our client, an author of a book chapter on AI in retirement, wanted to know where the industry
really stands. We refer to the client by role only.

### How it works

```mermaid
flowchart LR
    A["SEC EDGAR<br/>40 10-Ks<br/>8 firms, FY2021-25"] --> B["Find AI sentences<br/>278 passages"]
    B --> C["LLM classifier<br/>category C00-C12<br/>talk / plan / use<br/>specificity 1-5"]
    C --> G{"Guardrails<br/>label check +<br/>quote check"}
    G -- "fails: retry once,<br/>then flag" --> C
    G -- "passes" --> D["Eligible evidence<br/>plan/use in<br/>business categories"]
    D --> E["AI Adoption Index<br/>0-100 per firm-year"]
    E --> F["Dashboard +<br/>Ask the Agent"]
```

### Why it matters: talk is not use

![Mentions vs. use](part4/out_10k/results/fig3_mentions_vs_use.png)

AI mentions rose for every firm after ChatGPT, but described use often did not. Bank of America
has one of the highest mention scores and an index of 0: all its AI text is about risk,
regulation and strategy. Ranking firms by mentions alone barely matches ranking them by described use
(Spearman ρ = 0.32).

### Key results

- **Talk grew fast; described use did not.** AI passages in the 10-Ks rose from 7 in FY2021 to
  124 in FY2025. Of all 278, 95% are talk and 79% are about AI risk and governance. Only 10 describe a
  business use (7 use, 3 plan).
- **No firm described business use of AI before ChatGPT.** Every FY2021–22 index is 0. In FY2025,
  three of eight firms still score 0. The highest scores are about 53: T. Rowe Price, Schwab, MetLife
  and JPMorgan.
- **The ranking doesn't depend on our weights.** Equal weights give the same order (ρ = 1.00).
- **Guardrails make the labels trustworthy.** On a 60-passage human-labelled gold set, category
  accuracy is 90% with guardrails and 42% without. "Use" precision is 100% with them and 41% without.
  All 278 evidence quotes were verified against the filings.
- **An independent check agrees.** A blind LLM judge agreed with the human coders on 95% of categories.
  It agreed with the classifier on 99% of framings and scored F1 = 0.89 on which passages count.

Because the evidence is thin (10 passages from 5 distinct sentences), read the scores as patterns,
not precise rankings.

## Authors

| Member | Role | GitHub | Bio |
| --- | --- | --- | --- |
| Vidushi Bist | Person A: data sourcing, compliance and the agent | [@vidushi998](https://github.com/vidushi998) | Master of AI Systems Management student at Carnegie Mellon University with a background in Computer Science. She is interested in the intersection of AI and finance, and on this project built the data pipeline from SEC EDGAR and the LLM agent with its custom tools. |
| Yu-Hsuan Li | Person B: AI-use taxonomy and codebook | [@YuXuanL1](https://github.com/YuXuanL1) | Master of AI Systems Management student at Carnegie Mellon University with a background in Information Systems Management. |
| Han Yang | Person C: classifier, guardrails and evaluation | [@YHhange](https://github.com/YHhange) | Master of AI Systems Management student at Carnegie Mellon University with a background in Computer Science, Data Science and Applied Math. |
| Trisha Sharma | Person D: index construction and the Ask the Agent app | [@trisha30904](https://github.com/trisha30904) | Master of Science in AI Systems Management with a background in Mathematical Analytics and Operations Research |
| Megan Lin | Person E: dashboard design | [@meganxlin](https://github.com/meganxlin) |  Master of AI Systems Management student at Carnegie Mellon University with a background in Data Science. |

## Project scope

| | In scope | Out of scope |
| --- | --- | --- |
| **Question** | What firms *disclose* about their own AI: talk, plan or use | Whether firms actually run AI internally; AI performance or ROI |
| **Firms** | 8 U.S. public financial firms across 5 overlapping segments: JPMorgan Chase and Bank of America (banks); T. Rowe Price and BlackRock (asset management); Voya and Principal (retirement); MetLife (insurance); Charles Schwab (broker/wealth) | Private firms (Vanguard, Fidelity, TIAA file no 10-K); non-U.S. firms |
| **Documents** | Form 10-K annual reports from SEC EDGAR, one per firm per year (40 in total) | Earnings calls, press releases, news, company websites and job postings (terms of use forbid scraping), and 10-Qs, proxies and earnings 8-Ks (frozen out so years compare) |
| **Years** | FY2021–FY2025 (FY2021–22 is before ChatGPT) | Quarterly scores |
| **Unit** | One index per firm per fiscal year, 0–100 | Sentiment scores; stock-price prediction |

## Project details

| Part | Owner | What it does | Section |
| --- | --- | --- | --- |
| 1 | A | Collects the 40 10-Ks from SEC EDGAR within its access rules | [Part 1](#part-1-data-sourcing-and-compliance) |
| 1.5 | A | Tags each firm with its sectors, with cited evidence | [Part 1.5](#part-15-firm-universe) |
| 2 | B | AI-use taxonomy (C00–C12), talk/plan/use, specificity rubric, gold set | [Part 2](#part-2-categorization-taxonomy) |
| Agent | A | Tool-using LLM agent that labels every AI passage | [The agent](#the-agent) |
| 3 | C | Classifier, guardrails and evaluation | [Part 3](#part-3-ai-classification-and-guardrails) |
| 4 | D | The AI Adoption Index | [Part 4](#part-4-the-ai-adoption-index) |
| 5 | E, D | Dashboard and Ask the Agent app | [Part 5](#part-5-dashboard-and-ask-the-agent) |

## Part 1: Data sourcing and compliance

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

### Part 1 details

- `part1_check_sources.py` reads robots.txt (Python's `urllib.robotparser`), flags clauses in the terms you
  saved (scraping, AI/ML training, personal-use-only, reuse limits, APIs/RSS, rate limits, attribution) and
  writes `outputs/part1/source_register.csv` with an automatic recommendation and **blank human-decision
  columns** — a person reads `terms_evidence.csv` and decides.
- `polite_http.py` enforces the memo in code: declared User-Agent, 5 requests/second for SEC (1 per 5 s
  elsewhere), robots.txt checked before every page, everything cached, backoff on errors, and a request
  log in `outputs/compliance/`.
- Firm investor-relations sites are **not** scripted — their terms often forbid it (JPMorgan's do).
- `data/source_strategy.md` states which approved source types are primary evidence, supplemental
  evidence, or background only. It also adds Federal Reserve and FINRA material for regulatory context.

### Part 1 limits

- Segment-to-sector rules are judgment calls; they are in a file so they can be argued and changed.
- Segment revenue uses the 10-K's XBRL tags; if a firm tags revenue unusually, its segments come back
  empty and it falls to the SIC rule — check `needs_review`.
- Hand-entered tags for non-filers need a real citation before submission.
- Quarter labels are calendar quarters; firms with other fiscal years keep their real dates in the manifest.

## Part 1.5: Firm universe

### How Part 1.5 decides a firm's sectors

The assignment asks for **every** sector a firm belongs to, not one. Tags come from evidence, and
each one records where it came from (`evidence` column):

1. **Business segments (main method).** Reads the firm's reportable segments and their full-year
   revenue from the XBRL data in its latest 10-K, maps each segment to sectors with the rules in
   `data/segment_rules.csv`, and tags a sector only if its segments are **≥10% of revenue** (SEC's own
   segment test). Example — JPMorgan: Consumer & Community Banking + Commercial & Investment Bank → bank
   (primary, largest share); Asset & Wealth Management → asset management + wealth; Corporate → none.
2. **SIC code** for single-segment firms (BlackRock, T. Rowe Price).
3. **Recordkeeping test** for the retirement tag. "Retirement plan provider" is a business line, not a
   segment or SIC code, so the script checks the 10-K's "Item 1. Business" for recordkeeping language
   about retirement plans. It must find "recordkeeping" in the same sentence as a plan word — so a bank's
   regulatory "recordkeeping requirements" or its own employee 401(k) don't count.
4. **Manual tags with a citation** for firms with no 10-K (Vanguard, Fidelity, TIAA, Nationwide,
   Betterment) and for traits no filing states (fintech/AI-native). Set in `data/firms.csv`.

**Primary sector** = the one with the largest revenue share.
**Checks:** your `hand_sectors` labels are compared with the evidence; any difference, unmapped segment,
segment under 10%, or missing citation is listed in `needs_review`. A person confirms `final_sectors`.
**`--nlp-check`** (optional): TF-IDF or embedding similarity between each firm's description and the
sector definitions; if it suggests a sector the evidence didn't give, the firm is flagged for review.

### Refining the universe and coverage depth

The assignment says students should refine and expand the sectors and firms, and instructors should
adjust coverage to whichever chapter/sector needs the most depth. All of that is in data files — no code
changes:

| To… | Edit |
| --- | --- |
| Add or remove firms | `data/firms.csv` (CIK from SEC company search; leave blank for non-filers) |
| Add, split or drop a sector | `data/sector_plan.csv` (+ a definition in `data/sector_definitions.json` for the NLP check, and rules in `data/segment_rules.csv`) |
| Change how deep a sector goes | `data/sector_plan.csv`: `min_firms` and `backfill_quarters` (retirement defaults to 10+ firms, 16 quarters) |
| Turn on the optional pension sector | `data/sector_plan.csv`: `include = y` |
| Fix how a segment is read | `data/segment_rules.csv` — a row with a `firm_id` applies to that firm only and wins (e.g. MetLife's "Retirement & Income Solutions" is annuities → insurance, not recordkeeping) |

`outputs/part15/coverage_report.md` shows firms per sector against the plan and any shortfall.
`part1_edgar_pull.py` backfills each firm to the deepest depth among its sectors.
`data/segment_history.csv` records JPMorgan's Q2 2024 segment reorganization for later quarter-by-quarter coding.

## Part 2: Categorization taxonomy

Part 2 turns the filings into AI passages and a taxonomy built **from those passages** (not from the
starter list). Every passage gets three labels: **category** — what it is about
(`data/taxonomy.csv`); **framing** — whether the firm only *talks* about AI, *plans* it or *uses* it
(`data/framing_rules.csv`); and **specificity** 1–5 (`data/specificity_rubric.csv`). Nothing in
Part 2 touches the network.

**TP3 scope** (`data/part2_settings.json`): 10-K filings only, FY2021–FY2025, 8 firms
(`jpm bac trow blk voya pfg met schw`). The extractor reads every filing on disk inside that scope;
`--firms`, `--forms` and `--years` override it. `outputs/part2/ai_passages.csv` holds the 10-K
passages (187, 120 unique); the JPMorgan all-forms pool v0.1 was drafted from is kept in
`outputs/part2/archive/draft_jpm_all_forms/`. Neither is committed (the `text` column is verbatim
filing text).

```bash
python src/part2_extract_ai_passages.py             # passages + open_coding_sheet.csv (TP3 scope)
python src/part2_gold_sample.py                     # 60-passage gold set: two blank coder sheets + guide
python src/part2_label_tool.py --coder 1            # outputs/part2/label_tool_coder1.html (open in a browser)
python src/part2_label_tool.py --coder 1 --import ~/Downloads/gold_coder1.csv   # bring labels back
python src/part2_kappa.py                           # coder agreement (kappa) + disagreements sheet
python src/part2_kappa.py --finalize                # eval/gold_labels.csv once every disagreement is settled
python src/part2_skill_md.py                        # skills/ai-disclosure-labeling/SKILL.md (agent codebook)
python src/part2_taxonomy_doc.py                    # outputs/part2/taxonomy_document.md + .docx
python src/part2_sample_docs.py                     # (v0.1 only) stratified sample across form types
```

**Gold set.** `part2_gold_sample.py` draws 60 unique passages in scope, spread over firm × fiscal
year, and writes `gold_coder1.csv` (B) and `gold_coder2.csv` (C): same rows, same order, blank
`category`, `framing`, `specificity`, `evidence_quote`, plus `gold_rating_guide.md`. The coders label
on their own. The sheets stay in `outputs/part2/` (not committed — the `text` column is verbatim
filing text) and the script will not overwrite them (`--force` archives first). `--forms all` draws
from every form on disk instead.

**Labeling tool.** `part2_label_tool.py --coder N` writes `label_tool_coderN.html`, a single file that
opens in any browser: one passage at a time, category list with its rules, talk/plan/use buttons
(framings the category does not allow are disabled), the 1–5 rubric, the codebook in a side panel, and
the same checks as `part2_kappa.py`. Selecting text in the passage fills the evidence quote. It never
suggests a label. Work is autosaved in the browser; **Export CSV** saves `gold_coderN.csv` to
Downloads, and `--import` checks it against the gold set and copies it into `outputs/part2/` (old
sheet archived). The HTML embeds the passage text, so it is not committed.

**Agreement and gold labels.** When both sheets are filled, `python src/part2_kappa.py` checks every
label (known category, framing allowed for it, specificity 1–5, quote found in the passage), computes
Cohen's kappa for category and framing and quadratic-weighted kappa for specificity, and writes
`gold_agreement.md` and `gold_disagreements.csv` (rows where the coders differ, with blank `final_*`
columns; re-running keeps what is already filled). After B and C settle each disagreement,
`python src/part2_kappa.py --finalize` writes `eval/gold_labels.csv`, the agent's answer key — it
refuses while any row is unresolved or invalid. The script never fills in a label itself.

**Agent codebook (SKILL.md).** `skills/ai-disclosure-labeling/SKILL.md` tells the labeling agent how to
code one passage: the procedure, every category with its include/exclude rules and allowed framing,
the talk/plan/use rules, the specificity rubric, and the JSON output (`category`, `framing`,
`specificity`, `evidence_quote`, `rationale`). It is generated from `data/taxonomy.csv`,
`data/framing_rules.csv` and `data/specificity_rubric.csv` — after editing any of them, run
`python src/part2_skill_md.py` (a test fails if the committed file is out of date; `--check` tells
you without writing).

**Workflow.** How v1.0 was built: (1) extract passages; (2) open-code them in
`open_coding_sheet.csv` (a free-text `use_description` and a `proposed_category` per passage; rows
marked `duplicate` need no coding) and draft `data/taxonomy.csv`; (3) draw the gold set and code it
twice; (4) compute agreement, settle the disagreements, finalize `eval/gold_labels.csv` and write the
rules that came out of it into the data files; (5) regenerate `SKILL.md` and the taxonomy document.
v1.0 is frozen: a later change needs a `data/taxonomy_changelog.csv` entry and a re-run of
`part2_skill_md.py` and `part2_taxonomy_doc.py` — edit the CSVs, never the generated files.

**Which filings are read.** The folder tree `data/raw/edgar/<firm>/<period>/` is the source of truth
(hard links to `data/cache/`). Part 1 folders are named by quarter (`2024Q4`); the TP3 10-K pull uses
fiscal-year folders (`FY2024`) listed in `outputs/part1/tenk_manifest.csv`, and a filing found in
both is read once. `outputs/part1/edgar_manifest.csv` only adds dates and links, because
`part1_edgar_pull.py --firms X` rewrites it with firm X alone. Missing or empty files are listed,
never fatal. Each script prints a coverage table and warns about gaps: one firm only, one year only,
fewer than 30 documents, pilot firms with no filings.

**Sampling (v0.1 only).** The TP3 run reads every 10-K in scope and uses no document sample
(`doc_set = all_available`). For the v0.1 draft: unit = one filing (an 8-K's cover + EX-99.1 +
EX-99.2 count as one). Strata = firm × form, with the per-firm numbers in
`data/part2_sample_plan.csv` (10-K 2, 10-Q 2, 8-K 2, DEF 14A 1, ARS 2 → 9 per bank, 45 for the 5 pilot banks);
picks of a form are spread over different years.
Each firm × form has its own seeded random stream, so adding a bank later never changes the picks
for banks already sampled. The proxy (DEF 14A) and annual report (ARS, a PDF) are included because
most AI text sits there — a 10-Q usually has none.

**Freezing.** The default run writes `sample_manifest_draft.csv` only. `--freeze --reason` writes
`sample_manifest.csv` and refuses if one exists; replacing it takes `--freeze --resample --reason`,
which moves the old one to `outputs/part2/archive/` and logs the change in `sample_log.csv`.
Extraction uses the frozen sample if there is one; until then it reads every pilot filing on disk
and says so (`doc_set = all_available` on every row).

**Finding AI passages.** Terms are in `data/ai_keywords.csv`:
- `strong` terms always count. `AI` is case-sensitive and whole-word, so AGAINST, ABSTAIN, CHAIRMAN,
  "Said" and GlobalAI do not match (all occur in JPM proxies).
- `weak` terms (ML, algorithm, automation, predictive model, data science, RPA, virtual assistant)
  count only within 2 sentences of a strong term — e.g. the "automated valuation model" for home
  prices is not AI; at Bank of America "ML" means Merrill Lynch.
- `exclude` patterns veto hits inside them.

A passage is the hit sentence ± 1 sentence, and nearby hits merge up to 6 sentences
(`data/part2_settings.json`). The section is the nearest heading before the passage
(`data/part2_sections.csv`), and PDFs also keep the page number. The same text found twice — the
annual report reprints the 10-K's MD&A; risk factors repeat every year — gets `dup_of` = the
earliest passage, so it is coded once but still counted per filing later.

**The coding sheet is protected.** Re-running extraction keeps everything typed into
`open_coding_sheet.csv` (rows whose passage disappeared are kept as `orphaned`).

| To… | Edit |
| --- | --- |
| Add/remove AI terms or false-positive vetoes | `data/ai_keywords.csv` (quote a pattern that contains a comma) |
| Change how many filings per firm and form (v0.1 sample) | `data/part2_sample_plan.csv` |
| Change seed, firms, forms, fiscal years, passage window, gold-set size | `data/part2_settings.json` |
| Fix section labels | `data/part2_sections.csv` |
| Revise categories, rules and examples | `data/taxonomy.csv` (+ `data/taxonomy_starter_crosswalk.csv`) |
| Revise talk / plan / use or specificity | `data/framing_rules.csv`, `data/specificity_rubric.csv` |
| Record a taxonomy decision | `data/taxonomy_changelog.csv` |

### Taxonomy v1.0 (frozen 2026-11-27)

v0.1 was drafted with AI assistance from **JPMorgan only** — all 30 filings on disk on 2026-11-09,
147 unique passages. v0.2 (2026-11-26) added framing and specificity, `allowed_framing` per category
(C12 and C00 are always talk), and renamed C00. v1.0 adds the rules B and C settled while resolving the
60-passage 10-K gold set (agreement before discussion: category κ 0.81, framing κ 0.58, specificity
weighted κ 0.74): specificity for risk text, the own-model-failure rule, C11 use, and AI-as-trend = C00
(CHG10–CHG13). Insurance underwriting, portfolio construction, retirement sub-tags and a C05 split were
rejected for lack of 10-K evidence (CHG06–CHG09). Examples for C00, C11, C12 and talk now come from
10-Ks; the AI-use categories keep annual-report examples because the 10-Ks have almost no AI-use
passages outside the gold set, and examples never reuse gold passages (CHG05). Every change is in
`data/taxonomy_changelog.csv`.

| ID | Category | AI use? | Starter list |
| --- | --- | --- | --- |
| C01 | Fraud, financial crime & KYC | yes | kept; transaction screening moved in from Compliance |
| C02 | Credit underwriting & decisioning | yes | kept (lending only) |
| C03 | Risk management & modelling | yes | kept; risks *of* AI split out to C12 |
| C04 | Markets, trading & capital optimization | yes | kept, broadened; thin evidence |
| C05 | Advice, sales & personalization | yes | **merged** client-facing advice + marketing |
| C06 | Customer service, onboarding & client tools | yes | kept, broadened |
| C07 | Operations & process automation | yes | kept |
| C08 | Software engineering | yes | **split** from HR/internal productivity |
| C09 | Employee productivity, knowledge & HR | yes | kept (minus coding) |
| C10 | Research & investment insights | yes | kept, narrowed |
| C11 | AI strategy, investment & capability | no | **new** — most "hype" text |
| C12 | AI risk, governance & regulation | no | **new** — dominates 10-K risk factors and proxies |
| C00 | Not the firm's AI (incl. false positives) | no | **new** — macro, policy, trends, metaphors, glossary |

**No evidence in the sample:** portfolio construction/optimization, compliance surveillance and
regulatory reporting, insurance underwriting, AI for cyber-defence, customer chatbots. They stay
out of v1.0: the 10-Ks of the eight TP3 firms showed no AI-use evidence for them either.

### Part 2 limits

- **Drafted from one bank.** v0.1 was built from JPMorgan's filings alone (all forms, 147 unique
  passages), so the category boundaries started from how one bank describes AI. v1.0 checked them
  against the 10-Ks of the eight TP3 firms (BAC, BLK, JPM, MET, PFG, SCHW, TROW, VOYA; FY2021–2025),
  but no category was added from them: the proposed additions (CHG06–CHG09) found no 10-K
  evidence.
- **10-Ks say little about AI use.** The 10-K pool holds 187 AI passages (120 unique), and most of
  them are about risk, regulation or oversight: C12 is 43 of the 60 gold passages (72%), and only 7
  are framed as use. The index therefore mostly measures talk, and per-category scores for the
  AI-use categories rest on very few passages.
- **Examples come partly from annual reports.** Examples for C00, C11, C12 and talk are 10-K
  passages. The AI-use categories (C01–C10) and plan keep JPMorgan annual-report examples, because
  the 10-Ks have almost no AI-use passages outside the gold set, and examples must not reuse gold
  passages. Annual-report letters are promotional and unaudited, and their wording is less formal
  than a 10-K's.
- **A small gold set.** The 60 gold passages were coded by two people (B and C). Category agreement
  was high (κ 0.81) but framing was only moderate (κ 0.58); all 5 framing disagreements were use
  versus talk. The v1.0 rules (CHG10–CHG13) were written from these disagreements, so agreement on
  new passages may be lower than on the passages that shaped the rules.
  BAC supplies 16 of the 60 passages, so firm-level results are uneven.
- **Claims, not verified deployment.** Labels record what a firm *says* in its filing. A `use`
  label means the filing states the AI is in place, not that it was independently checked.
- **Keyword recall.** Uses described without any AI term ("models that flag suspicious payments") are
  missed, and weak terms are dropped unless a strong term is near. Precision is measurable (C00
  passages); recall is not.
- **Text quality.** Flattened HTML tables can form one huge "sentence" (trimmed to 3,000 characters
  and marked `truncated`). Section labels are best-effort (nearest heading), so a passage's section
  can be wrong.
- **Duplicates.** Near-identical text (≥80% overlap, same firm) is coded once. Small year-to-year edits
  to boilerplate can hide inside a duplicate group — check `dup_score` when tracking wording changes.
- **Passage ids** come from accession + file + start position, so changing the window settings changes
  ids, and the gold labels and codebook citations would no longer match.
- **Drafted with an AI assistant.** Definitions, rules and paraphrased examples were drafted with AI
  assistance. The team reviewed them while coding and adjudicating the gold set, but every paraphrase
  should still be checked against its cited passage.

## The agent

An LLM agent (Gemini by default) labels every AI passage in the 40 10-Ks. The model **plans**: it
decides which tool to call next, with what inputs, and when it is done. Our code **acts**: it runs
the tool and hands the result back. Every call is logged.

**Run it** (needs `EDGAR_USER_AGENT` and one model key, e.g. `GEMINI_API_KEY`, in `.env`):

```bash
python3 src/part1_edgar_pull.py --core --tenk 2021 2025          # the 40 10-Ks + outputs/part1/tenk_manifest.csv
python -m agent.agent --firm jpm --fy 2025 2025                    # one firm, one year
python -m agent.agent --core --fy 2021 2025                        # all 8 core firms
python -m agent.agent --core --fy 2021 2025 --guardrails off       # comparison run
python -m pytest -q tests                                          # offline tests, no key or network
```

Options: `--provider gemini|anthropic|groq|github`, `--model`, `--max-steps` (default 120),
`--offline` (cached SEC files only), `--planner scripted` (no model; for testing).

**The 7 tools** (`agent/tools.py`, `agent/agent.py`). Each has a description and an input schema
written for the model.

| Tool | Owner | What it does |
| --- | --- | --- |
| `list_filings` | A | A firm's 10-Ks on EDGAR, one original per fiscal year (amendments skipped); reports missing years |
| `fetch_filing` | A | Downloads one 10-K (cached), converts it to text, returns its size and sections, not the text |
| `find_ai_passages` | A | One passage per AI sentence (focus sentence + one sentence each side), with section and exact character offsets; case-sensitive, so "AIG" is not AI; paged |
| `get_codebook` | B | The labelling rules from `skills/ai-disclosure-labeling/SKILL.md` |
| `classify_passage` | C | Category, framing, specificity, exact quote, rationale (`agent/classify.py` calls C's `src/part3_*.py`) |
| `verify_quote` | C | Is the quote word for word in the 10-K? (`agent/verify.py`); a failed quote is re-labelled once, then flagged |
| `score_firm` | D | The firm's index from the verified labels (`part4/`) |

**How the loop is kept in check**
- **Every tool call is logged** to `outputs/agent/runs/<run>/trace.jsonl`, with a `report.md` and `summary.json` per run.
- **Steps are capped** (`--max-steps`). Long tool results are shrunk and paged, so the model always
  receives valid JSON and nothing is silently skipped.
- **A model failure** (overload, rate limit, bad key) ends the run cleanly and keeps the work done so far.
- **After the run, code checks** any quote the agent did not verify itself
  (`checked_by_code_not_agent` in `summary.json`).
- **Fixed label set:** a category outside C00-C12, framing outside talk/plan/use or specificity
  outside 1-5 makes a label invalid.
- **Teammates' code plugs in without changing the loop:** `agent/classify.py`, `agent/verify.py` and
  `part4/` replace clearly labelled stand-ins (`AGENT_STANDINS=1` forces the stand-ins, as the tests do).

**Outputs** (team format, read by Part 4 and the app):
- `outputs/agent/ai_passages.csv`: every AI passage with firm, fiscal year, section and text.
- `outputs/agent/agent_labels.csv`: `passage_id, category, framing, specificity, evidence_quote,
  quote_verified, rationale, model, guardrails`.

**Result on the 8 core firms, FY2021-25:** 40 10-Ks, 278 AI passages, all 278 quotes verified, 0 flagged.
AI passages per year: 7 (FY2021), 9, 48, 90, 124 (FY2025).

## Part 3: AI classification and guardrails

### Classification pipeline

The classification pipeline uses Gemini 3.5 Flash Lite with the frozen v1.0 taxonomy in `skills/ai-disclosure-labeling/SKILL.md`.

Each AI-related passage is classified into three dimensions:

- **Category:** C00–C12, representing the subject of the disclosure.
- **Framing:** `talk`, `plan`, or `use`, distinguishing general discussion, concrete plans, and implemented activities.
- **Specificity:** An ordinal score from 1 to 5 measuring the level of detail in the disclosure.

Each classification also includes a verbatim evidence quote and a short rationale to support traceability and human review.

### Guardrail design

| Guardrail | Implementation |
|---|---|
| Codebook grounding | Uses the frozen taxonomy, decision rules, specificity rubric, and worked examples. |
| Structured output | Enforces a fixed JSON schema with predefined categories, framing values, and specificity scores. |
| Label validation | Rejects invalid category–framing combinations, out-of-range scores, and other rule violations. |
| Evidence verification | Checks whether the evidence quote appears in the original source text after whitespace and line-break hyphenation normalization. |
| Retry and flagging | Provides error feedback and retries classification once. Persistent failures are flagged or rejected. |
| False-positive identification | Identifies C00 passages that should be excluded from AI adoption scoring. |

The classifier and verification modules passed 23 automated unit and mock integration tests. A live Gemini integration test also successfully classified a real SEC 10-K passage and verified its evidence against the original filing.

### Gold-set evaluation

The classifier was evaluated against 60 adjudicated reference passages drawn from the SEC 10-K filings of eight financial institutions.

Both experimental configurations used the same model and the same passages:

- **Guardrails OFF:** Minimal classification instructions, without enforced structured output, the full codebook, validation, or corrective retries.
- **Guardrails ON:** The frozen codebook, structured output, label validation, evidence verification, and corrective retries.

### Guardrails with vs. without

| Metric | Without guardrails | With guardrails |
|---|---:|---:|
| Category accuracy (strict IDs) | 41.67% | **90.00%** |
| Category accuracy (normalized IDs) | 63.33% | **90.00%** |
| Category macro-F1 | 0.260 | **0.847** |
| Category Cohen's kappa | 0.204 | **0.800** |
| Framing accuracy | 81.67% | **98.33%** |
| Framing macro-F1 | 0.658 | **0.971** |
| Framing Cohen's kappa | 0.524 | **0.933** |
| Specificity accuracy | 55.00% | **65.00%** |
| Specificity MAE | 0.533 | **0.383** |
| Specificity weighted kappa | 0.536 | **0.667** |
| Invalid category outputs | 15 | **0** |
| Invalid label outputs | 17 | **0** |
| Non-verbatim evidence quotes | 8 | **0** |
| Passage-level quote verification rate | 86.67% | **100%** |
| False predictions of use | 10 | **0** |
| Use precision | 41.18% | **100%** |
| Use recall | **100%** | 85.71% |
| C00 recall | 25.00% | **100%** |

The most important result is the reduction in false predictions of AI use from 10 to zero. Without guardrails, the model predicted 17 passages as use, compared with seven in the gold set. With guardrails, the model correctly identified six of the seven use passages without producing false use predictions.

This directly addresses the business risk of interpreting general AI mentions and risk disclosures as actual AI adoption. The improvement in C00 recall also supports the exclusion of irrelevant disclosures from downstream index calculations.

The experiment measures the combined effect of the guardrails rather than the independent causal contribution of each component. The firm-level index impact is evaluated separately in Part 4.

### Full-filing evidence verification

Following the passage-level evaluation, all 60 accepted evidence quotes from the guardrails-on experiment were checked against 28 original SEC 10-K filing files.

- Evidence verified: 60/60
- Verification coverage: 100%
- Full-filing verification rate: 100%
- Missing filings: 0
- Filing errors: 0

Quote verification establishes textual provenance, but does not independently establish the correctness of a classification or the truth of a firm's disclosure.

### Reproducibility and demonstration

The evaluation can be reproduced using the following scripts:

| File | Purpose |
|---|---|
| `src/part3_classify_passage.py` | Codebook-grounded classification |
| `src/part3_verify_quote.py` | Deterministic evidence verification |
| `src/part3_agent_classifier.py` | Classification and verification integration |
| `src/part3_evaluate_gold.py` | Guardrails-on gold-set evaluation |
| `src/part3_evaluate_guardrails_off.py` | Unconstrained baseline evaluation |
| `src/part3_compare_guardrails.py` | Guardrails comparison |
| `src/part3_verify_full_filings.py` | Full-filing evidence audit |
| `notebooks/guardrails_demo.ipynb` | Interactive demonstration |

Evaluation results are available in `eval/`, including overall metrics, per-category performance, per-framing performance, and the guardrails comparison table.

The demonstration notebook uses cached results from actual Gemini predictions by default, executes evidence verification against original filings, and demonstrates corrective retry through a controlled simulation. An optional live API mode is also available.

The notebook completed a local cached-mode run in 2.81 seconds, meeting the two-minute execution requirement. Reproduction requires access to the corresponding prediction files and original filings.

## Part 4: The AI Adoption Index

*Owner: Person D. Code: [`part4/`](part4/README.md). Component rules: Part 3 (Person C, `src/part3_calculate_metrics.py`). Labels: Person A's agent, using Person C's classifier and Person B's taxonomy v1.0.*

```bash
python part4/src/p4_from_agent.py --root . --out-dir part4/out_10k     # index
python part4/src/p4_results.py --out-dir part4/out_10k                 # tables + figures
```

### What it does

Part 4 turns the agent's verified passage labels into **one 0–100 score per firm per fiscal year**, using the component rules defined in Part 3 and the client's weights:

```
40 10-Ks (Part 1) ─► 278 AI sentences (agent) ─► labels: category · talk/plan/use · specificity · verified quote
                                                   │      (Person C's classifier via the agent; Gemini)
                                                   ▼
        eligible adoption evidence ─► five 0–100 metrics ─► client-informed index + equal-weight index
```

The agent calls Part 4 as its **`score_firm`** tool. It returns, for each fiscal year:
- both indexes and the five metric scores,
- coverage status and quality flags,
- the strongest verified evidence.

### Scope

- **Documents:** 10-K annual reports only.
- **Years:** FY2021–FY2025. FY2021–22 is pre-ChatGPT.
- **Firms:** 8 public firms: JPMorgan and Bank of America (banks), T. Rowe Price and BlackRock (asset management), Voya and Principal (retirement), MetLife (insurance), Schwab (broker/wealth). Firms carry several sector tags.
- **Unit:** firm × fiscal year. Annual filings are never split into quarterly points.

### Eligible evidence

All **278** AI sentences were labelled by the agent, and **all 278 evidence quotes were verified** word-for-word against the 10-K text. A sentence counts as **adoption evidence** only if:
- the firm describes its own AI as **plan** or **use** (not talk),
- it falls in one of the ten **business-use categories C01–C10**. AI strategy and capability statements (C11), AI risk and regulation (C12) and false positives (C00) never count,
- its quote is verified.

Each passage counts as one use case unless the labels carry a `use_case_id`; passages sharing an ID count once, with their highest specificity, and as "use" if any of them says so. These rules are Part 3's, and an automated test checks that Part 4's five metrics match `src/part3_calculate_metrics.py` exactly.

### The five metrics and the index

| Metric | 0–100 calculation | Client-informed weight |
|---|---|---|
| **A** Deployment | 100 × share of use cases described as in use (plan = 0) | 30% |
| **S** Specificity | 25 × (average use-case rating − 1), rating 1–5 | 25% |
| **B** Breadth | 100 × distinct business-use categories (C01–C10) ÷ 10 | 20% |
| **I** Investment | Separately verified annotation: none 0, announced 50, documented 100 | 15% |
| **D** Mention density | 100 × min(1, adoption-evidence sentences per 1,000 sentences ÷ 10) | 10% |

- **Client-informed index** = 0.30A + 0.25S + 0.20B + 0.15I + 0.10D. The weights come from our client's importance ratings, so real deployment counts three times as much as mention volume.
- **Equal-weight index** = the average of the five.
- **Verified:** the implementation reproduces the specification's check (60, 80, 75, 50, 100 → **70.75** and **73.00**) as an automated test.
- **Investment:** no verified investment annotations exist yet (`outputs/part3/investment_annotations.csv`, Part 3's format), so its 15% is spread proportionally over the other four metrics, flagged on every row. When the file is added, Part 4 uses it automatically.

**Missing data is not zero:**

| Situation | Result |
|---|---|
| 10-K missing | No score |
| Some labels unresolved | Score marked *provisional* and kept out of headline comparisons |
| Complete 10-K with no eligible evidence | **0**, labelled "zero disclosed evidence, not verified absence of AI" |

The **mention score** = the same density formula applied to *all* AI sentences, talk included. It is our "mentions" benchmark.

### Results

![AI density heatmap](part4/out_10k/results/fig1_density_heatmap.png)

**AI talk in 10-Ks (AI sentences per 1,000 sentences):**

| | FY2021 | FY2022 | FY2023 | FY2024 | FY2025 |
|---|---|---|---|---|---|
| T. Rowe Price | 0.00 | 0.00 | 1.64 | 8.49 | **10.80** |
| BlackRock | 0.82 | 0.82 | 6.34 | 6.63 | 9.10 |
| Bank of America | 1.03 | 1.86 | 2.36 | 5.94 | 8.03 |
| Voya | 0.00 | 0.00 | 1.78 | 2.08 | 3.31 |
| JPMorgan | 0.19 | 0.00 | 0.36 | 1.86 | 3.04 |
| MetLife | 0.00 | 0.00 | 2.39 | 2.96 | 2.86 |
| Schwab | 0.00 | 0.00 | 0.39 | 0.81 | 2.16 |
| Principal | 0.00 | 0.00 | 0.00 | 0.50 | 0.77 |

FY2023, the first 10-Ks written after ChatGPT, is the turning point: five of eight firms go from no AI text to measurable levels. Even the highest value, about one sentence in a hundred, shows AI is still a minor topic in formal filings.

![Mentions vs. use](part4/out_10k/results/fig3_mentions_vs_use.png)

**Mentions vs. use, by firm:**
- **AI talk rose for every firm, but described use often didn't.** Bank of America, Voya and Principal mention AI increasingly yet describe no business use of AI in any year (index 0). Bank of America has one of the highest mention scores; its AI text is risk, regulation and strategy.
- **JPMorgan, Schwab and T. Rowe Price** reach about 53 from FY2024, and **MetLife** from FY2025, each from one deployed use case: AI in the firm's models (JPMorgan, Schwab), AI-supported quantitative investment models (T. Rowe Price) and an AI-driven employee learning platform (MetLife).
- **BlackRock** scores about 17.5 from FY2023: its only business-use evidence is a plan (AI copilots for its Aladdin platform). Its other AI text is strategy (C11) or risk (C12).
- **No firm describes business use of AI before ChatGPT.** Every FY2021–22 score is 0.

**By sector (FY2025):**

| Sector | Firms | Mention score | Client-informed index |
|---|---|---|---|
| Broker / wealth | 3 | 44.1 | 35.2 |
| Asset management | 4 | 57.3 | 30.8 |
| Retirement | 6 | 47.0 | 29.3 |
| Bank | 2 | 55.4 | 26.3 |
| Insurance | 3 | 23.1 | 17.5 |

- **Mentions rose sharply after ChatGPT; described use grew much less.** Mean mention scores went from 0–9 (FY2021–22) to 23–57 (FY2025), while no sector's index passes 36.
- **Talk kept growing while described use stalled.** Between FY2024 and FY2025 the index was flat in asset management (30.8), banks (26.3) and broker/wealth (35.1 → 35.2), even though their mention scores rose by 14–16 points. Retirement and insurance rose only because MetLife's first use case appeared.
- **Asset managers and banks have the widest gap between talk and use,** with an index about half their mention score.

### Robustness

| Alternative ranking | Mean Spearman ρ (FY2023–25) | Max rank shift (of 8) |
|---|---|---|
| Equal weights (20% each) | 1.00 | 0 |
| Peer min-max scaling | 1.00 | 0 |
| Peer-relative z-score index (FY2021–22 baseline, six components) | 0.75 | 3 |
| **Mentions only** | **0.32** | **5** |

- **The ranking does not depend on the weights.** Equal weights or another scaling method give the same order.
- **Mentions are a poor guide to use.** Ranking firms by AI talk alone agrees only weakly with ranking them by described use (ρ = 0.32), and one firm moves five of eight places.
- FY2021–22 are excluded from the comparison because every firm scores 0.

### Limitations

- **Thin evidence.** Every non-zero firm-year rests on a single business-use sentence, and the ten such firm-years come from only five distinct sentences, each repeated in consecutive 10-Ks. One sentence moves a firm from 0 to about 53, and four firms share that score. We report evidence counts next to every score (`firm_quarter_index.csv`) and treat results as patterns, not precise measurements. A minimum-evidence rule is a proposed refinement.
- **Borderline labels.** Schwab's sentence describes how it governs model risk, including AI; it is labelled model use (C03) but could be read as governance (C12). BlackRock's identical sentence is labelled C05 in FY2023 and C10 afterwards. Neither changes a score, but both show the classifier is not perfectly consistent.
- **Use cases are passages.** The labels carry no `use_case_id`, so two sentences about the same tool would count twice (flagged on every row; it does not happen in the current data).
- **Disclosure, not adoption.** The index measures what firms say in 10-Ks, not what they run. 10-Ks are narrow: annual reports contain far more AI discussion, and retirement-specific AI barely appears in 10-Ks.
- **Small, overlapping groups.** 8 firms; sector groups hold 2–6 firms and overlap because firms carry several tags.
- **LLM labels and guardrails.** Labels come from an LLM with codebook, schema and quote guardrails, and the index uses guardrails-on labels only. Part 3's evaluation on 60 human-labelled passages (`eval/guardrails_comparison.csv`) shows why: without guardrails, the classifier labelled 10 risk or strategy passages as AI "use" (0 with guardrails), and category accuracy fell from 90% to 42%. Because deployment is 30% of the index and "use" labels drive it, unguarded labels could inflate scores for firms whose AI text is mostly risk and regulation, such as Bank of America and Voya, and hide the gap between talk and use.
- **Investment not yet verified.** Its 15% weight is re-spread. Pilots score as "plan" (0), as in Part 3's rules.

## Part 5: Dashboard and Ask the Agent

### Dashboard

**Live:** https://dream-iron-29788365.figma.site/ (built in Figma Make by Person E from
`part4/out_10k/` results)

The dashboard is for a reader who wants the answer first and the evidence one click later.
- **Tabs:** Overview, Compare firms, Evidence library, Ask the Agent, and Methodology & weighting.
- **Filters:** firm (8), sector (5) and fiscal year (FY2021–FY2025).
- **Overview:**
  - an executive brief;
  - the headline FY2025 score against sector peers;
  - mention density over time;
  - the adoption trajectory;
  - "why this score" (component weights and quality flags);
  - category breakdown;
  - talk vs. actual use;
  - the verified evidence behind each score;
  - a peer ranking.
- **Methodology & weighting:** the index rules and the client-informed weights.

### Ask the Agent

**Live:** https://adopt-ai-index.onrender.com.
**Code:** [`app/`](app/README.md).

![Ask the Agent](docs/img/ask_agent_preview.png)

Ask a question in plain English and the agent decides how to answer, showing every tool call as it happens:
- **Questions about scores, rankings or reasons** ("Why does Bank of America score 0?"): the agent reads
  the team's verified results with an 8th tool, `lookup_published_results`, and answers in seconds.
- **"Run a fresh analysis of T. Rowe Price's FY2025 10-K":** the agent runs the full workflow with the
  team's 7 tools. The steps are list → fetch → find AI sentences → codebook → label → verify quotes → score.
- **Guardrails off:** no codebook, no quote checks and no shortcut to verified results. Part 3's
  with-vs-without comparison, live.

The app never overwrites the official label files: they are backed up before a live run and
restored afterwards. **Cached replays** of real runs keep the demo working if the network or the
model's free tier fails. API keys live only in the hosting service's secret settings.

## What's next?

**Future development**
- **More document types.** Add annual reports, proxies and earnings 8-Ks, where most AI discussion
  happens. 10-Ks are narrow, and retirement-specific AI barely appears in them.
- **More firms, especially retirement providers.** This is the client's focus, and each sector
  group currently holds only 2–6 firms.
- **Fill the missing index component.** Add verified investment annotations (15% weight, now
  re-spread) and stable use-case IDs, so two sentences about one tool count once.
- **A minimum-evidence rule,** so one sentence can't move a firm from 0 to about 53.
- **A truly held-out test set** labelled after the codebook was frozen, plus client review of a
  sample of labels.
- **Tone and sentiment over time,** which the dashboard has a slot for but the labels don't yet support.
- **A yearly refresh** as new 10-Ks arrive (`part4/REFRESH.md`).

**Open concerns**
- **Thin evidence.** The ten non-zero firm-years come from five distinct sentences, so one label
  change moves a score a lot. A human review of the index sentences suggests BlackRock's only
  business-use sentence may be strategy (C11), which would drop it to 0. It also suggests MetLife's
  specificity may be 4. Both corrections are still pending a team decision.
- **The gold set is not fully independent.** Settling coder disagreements shaped codebook v1.0, so the
  90% / 98% accuracy figures are probably somewhat optimistic.
- **Model drift.** Labels come from a commercial LLM (`gemini-3.5-flash-lite`). A provider update can
  change answers, so every model change needs a re-run of the gold-set evaluation.
- **Disclosure bias.** Firms that write longer, more detailed 10-Ks can look more advanced.

## Responsible AI

### Disclosure is not proof of adoption

The AI Adoption Index measures evidence of AI-related activities disclosed in public SEC filings. It does not directly measure firms' internal AI deployment, technical capabilities, operational performance, or undisclosed investments.

The absence of qualifying evidence should therefore not be interpreted as evidence that a firm does not use AI.

### Evidence traceability and reputational risk

Incorrectly labeling a firm as overstating its AI capabilities or engaging in AI washing could create reputational harm.

To mitigate this risk, accepted classifications carry a source passage identifier, an evidence quote, and a rationale. The verification process checks whether the quoted evidence exists in the original filing, while invalid outputs are rejected or flagged for review.

However, a verified quote establishes that the text exists, not that the firm's claims are independently true or that the model's interpretation is necessarily correct.

### Human oversight and taxonomy governance

The taxonomy was initially developed with AI assistance and subsequently reviewed, refined, and frozen by the team as version 1.0.

Reference labels were established through coding and adjudication. Model predictions were then evaluated against these labels using accuracy, Cohen's kappa, macro-F1, and specificity agreement.

Because gold-set disagreements informed the final taxonomy rules, the gold set is an adjudicated evaluation benchmark rather than a fully independent held-out test set. Any AI assistance used during reference labeling should be disclosed when interpreting inter-rater agreement.

Ambiguous classifications and consequential disagreements should remain subject to human review.

### Precision–recall trade-off

The guardrails prioritize reducing unsupported claims of AI adoption. On the gold set, use precision increased from 41.18% to 100%, while use recall decreased from 100% to 85.71%.

This conservative approach reduces the risk of overstating adoption but may underestimate legitimate AI activities. It should not be interpreted as eliminating all classification errors.

### Disclosure and sampling bias

Financial institutions differ in disclosure length, reporting practices, regulatory obligations, and willingness to describe AI activities publicly. Firms with more extensive disclosures may appear more advanced even when their underlying capabilities are comparable.

The current scope is limited to SEC 10-K filings from eight publicly traded financial institutions covering fiscal years 2021–2025. Private firms and undisclosed AI activities are excluded.

The evaluation set is also imbalanced: 43 of the 60 passages belong to C12, and only seven are labeled as use. Seven taxonomy categories have no gold-set examples. Overall accuracy must therefore be interpreted alongside per-category results, class support, and use precision and recall.

### Data access, privacy, and security

Data collection is designed to follow SEC EDGAR fair-access requirements, including declared User-Agent information and request-rate limits. Restricted websites and unauthorized scraping are outside the project scope.

API credentials must be stored in local environment variables or the hosted application's secret manager and must never be committed to the repository.

The classifier treats filing content as untrusted source data rather than instructions, reducing the risk of document-based prompt injection.

### Index-specific safeguards

- **A low score is not evidence that a firm doesn't use AI,** and a high score is not proof that it does.
- **Every non-zero score links to verified quotes** (`evidence_library.csv`) that can be checked against the filing.
- **Source gaps are kept separate from "nothing disclosed"** (`source_coverage.csv`).
- **Labels whose quotes fail verification are excluded,** never guessed.

### Appropriate use

The index is intended as a research and decision-support tool for comparing disclosed AI adoption signals. It should not be used as the sole basis for investment decisions, regulatory assessments, or definitive judgments about a firm's AI capabilities.

Future improvements should include independent held-out evaluation, broader coverage of underrepresented categories, additional filing sources where permitted, and continued human review.

## Reproduce the project

### Scripts by part

| Part | Script | What it produces |
| --- | --- | --- |
| 1 — Sourcing & ethics | `src/part1_check_sources.py` | Source register: robots.txt check + flagged terms-of-use clauses per site |
| 1 — Sourcing & ethics | `src/part1_edgar_pull.py` | 10-K/10-Q/earnings 8-K/proxy filings per firm from SEC's official APIs (12 quarters; 16 for retirement firms) |
| 1.5 — Firm universe | `src/part15_build_universe.py` | Every firm tagged with the sectors it belongs to, each tag backed by cited evidence, plus a coverage report |
| 2 — Taxonomy | `src/part2_sample_docs.py` | (v0.1 only) Stratified 30–50 filing sample across form types + coverage report |
| 2 — Taxonomy | `src/part2_extract_ai_passages.py` | Every AI passage with firm/quarter/form/section/page + a blank open-coding sheet |
| 2 — Taxonomy | `src/part2_taxonomy_doc.py` | The taxonomy document (deliverable, Markdown + Word) built from `data/taxonomy.csv`, with every cited passage checked |
| 2 — Taxonomy | `src/part2_gold_sample.py` | 60-passage gold set: two identical blank coder sheets + labeling guide |
| 2 — Taxonomy | `src/part2_label_tool.py` | One-file HTML labeling tool per coder; imports the exported sheet back |
| 2 — Taxonomy | `src/part2_kappa.py` | Coder agreement (Cohen's kappa), disagreements sheet, `eval/gold_labels.csv` |
| 2 — Taxonomy | `src/part2_skill_md.py` | `skills/ai-disclosure-labeling/SKILL.md`: the agent's codebook, built from `data/` |
| 1 — TP3 data | `src/part1_edgar_pull.py --core --tenk 2021 2025` | The 40 10-Ks (8 core firms × FY2021–25) + `outputs/part1/tenk_manifest.csv` |
| Agent (A) | `python -m agent.agent` | The tool-use agent: labels every AI passage → `outputs/agent/agent_labels.csv` |

### Set up (once)

1. Open this folder in VS Code (**File → Open Folder…**). Install the **Python** extension if prompted.
2. In a terminal (**Terminal → New Terminal**):
   ```bash
   python -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
   Then **Ctrl/Cmd+Shift+P → Python: Select Interpreter → .venv**.
3. Copy `.env.example` to `.env` with your **team** name and a **shared team email**. SEC requires
   every automated request to say who is asking; the scripts refuse to run without it.
4. Check it works (no internet needed): `pytest`, or the flask icon (Testing panel).

### Run, in this order

Every script is in **Run and Debug** (Ctrl/Cmd+Shift+D). Or in the terminal:

```bash
# Part 1a - save each site's terms of use by hand into data/terms/<source_id>.txt, then:
python src/part1_check_sources.py

# Optional RSS collection: only after you personally enter `approved` for the source
# in outputs/part1/source_register.csv and confirm the official feed URL.
python src/rss_pull.py --source businesswire --rss-url 'https://official-feed-url-here'

# Optional HTML web scraping: add only Terms-approved public URLs to data/web_targets.csv,
# change that source's access_method to web, then run:
python src/web_scrape.py

# Approved supplemental news metadata from GDELT (one firm first):
python src/gdelt_news.py --firms jpm

# Part 1.5 - tag the firm universe (run before the full pull: it sets each firm's backfill depth)
python src/part15_build_universe.py --firms jpm     # one firm
python src/part15_build_universe.py                 # all firms
python src/part15_build_universe.py --nlp-check     # add an NLP second opinion

# Part 1b - download filings
python src/part1_edgar_pull.py --dry-run            # list only
python src/part1_edgar_pull.py --firms jpm
python src/part1_edgar_pull.py                      # every SEC filer
```

Results land in `outputs/`. Everything downloaded is cached in `data/cache/`, so re-runs are fast.

## Research basis

**Why an LLM labels the passages.** Keyword counts find AI text but cannot tell what it says.
Cao, Liu, Qiu and Zhao (2024) make the same point for 10-Ks: a keyword can sit in a sentence about
products, costs or risk, and only the context shows which. Their two-step method is close to ours.
They locate AI keywords in 10-Ks of U.S. public firms (2010–2023), then have ChatGPT-4o, zero-shot,
classify the text around each hit: five uses in Items 1 and 7 (for example product development and
operational efficiency) and six risk types in Item 1A (for example regulatory and cybersecurity).
They find that AI disclosure rose from about 2% of firms in 2010 to about 20% in 2023, tracks the share of
AI-skilled employees, and helps predict growth and efficiency. On whether LLMs can do this kind of coding,
Bermejo, Gago, Gálvez and Harari (2025) compared four LLMs and outsourced student coders against
expert labels on five tasks in 210 news articles. The LLMs were more accurate on every task, most of
all on tasks that need context, and were more consistent.

**Why we still check the labels.** Bermejo et al. add their own caveats. Provider updates changed
GPT-3.5-turbo's answers between runs months apart, and errors are most likely on fine-grained,
context-heavy tasks. They advise tracking model versions and re-evaluating whenever a commercial
model changes. LLM accuracy also depends on the task. Kristensen-McLachlan et al.
(2025) tested ChatGPT and open-source LLMs on simple binary labeling of news-media tweets. Results
varied widely across tasks, prompts and zero- versus few-shot setups, and a supervised DistilBERT
classifier trained on human labels usually did better. The authors advise caution in using ChatGPT
for substantive annotation and recommend human-labeled data instead. They also note that their own
human coders did not agree perfectly, so no automated labeler should be expected to. We keep the LLM
for its reach across many filings and label types, but we measure it against human labels instead
of trusting it. Two of us coded a 60-passage 10-K gold set on our own (category κ 0.81, framing κ 0.58,
specificity weighted κ 0.74). We settled the
disagreements and froze the answers in `eval/gold_labels.csv`. Every agent label must carry an
evidence quote, and `verify_quote` checks that it appears word for word in the filing.

**What we add.** Cao et al. ask *what* AI is used for. They do not ask whether the firm says it
uses AI, plans to, or only mentions it, and as far as we can tell they check only their keyword step
against human reading, not ChatGPT's labels. Our codebook adds two labels to each passage. Framing
(talk, plan or use) separates claims of deployment from boilerplate, which matters because regulators
have warned about "AI washing". Specificity (1–5) scores how concrete the claim is. Both are tested
against human labels before the index uses them. We also restrict the scope to the 10-Ks of eight
financial firms, where AI text is mostly about risk, regulation and oversight (C12 is 72% of the gold set).

## References

- Bermejo, V. J., Gago, A., Gálvez, R. H., & Harari, N. (2025). LLMs outperform outsourced human
  coders on complex textual analysis. *Scientific Reports, 15*, 40122.
  https://doi.org/10.1038/s41598-025-23798-y
- Cao, Y., Liu, M., Qiu, J., & Zhao, R. (2024). *Information in disclosing emerging technologies:
  Evidence from AI disclosure* [Working paper]. SSRN. https://doi.org/10.2139/ssrn.4987085
- Kristensen-McLachlan, R. D., Canavan, M., Kárdos, M., Jacobsen, M., & Aarøe, L. (2025). Are
  chatbots reliable text annotators? Sometimes. *PNAS Nexus, 4*(4), pgaf069.
  https://doi.org/10.1093/pnasnexus/pgaf069
