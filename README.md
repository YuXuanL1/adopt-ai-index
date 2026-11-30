# AI Adoption Index — Parts 1, 1.5 and 2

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

## 1. Set up (once)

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

## 2. Run, in this order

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

## 3. How Part 1.5 decides a firm's sectors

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

## 4. Refining the universe and coverage depth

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

## 5. Part 1 details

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

## 6. Limits to state in your methodology

- Segment-to-sector rules are judgment calls; they are in a file so they can be argued and changed.
- Segment revenue uses the 10-K's XBRL tags; if a firm tags revenue unusually, its segments come back
  empty and it falls to the SIC rule — check `needs_review`.
- Hand-entered tags for non-filers need a real citation before submission.
- Quarter labels are calendar quarters; firms with other fiscal years keep their real dates in the manifest.

## 7. Part 2 — Categorization taxonomy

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

## 8. Part 2 limits to state in your methodology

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

## 9. Research basis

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

## 10. References

- Bermejo, V. J., Gago, A., Gálvez, R. H., & Harari, N. (2025). LLMs outperform outsourced human
  coders on complex textual analysis. *Scientific Reports, 15*, 40122.
  https://doi.org/10.1038/s41598-025-23798-y
- Cao, Y., Liu, M., Qiu, J., & Zhao, R. (2024). *Information in disclosing emerging technologies:
  Evidence from AI disclosure* [Working paper]. SSRN. https://doi.org/10.2139/ssrn.4987085
- Kristensen-McLachlan, R. D., Canavan, M., Kárdos, M., Jacobsen, M., & Aarøe, L. (2025). Are
  chatbots reliable text annotators? Sometimes. *PNAS Nexus, 4*(4), pgaf069.
  https://doi.org/10.1093/pnasnexus/pgaf069

## Part 3 — AI Classification and Guardrails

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

### Appropriate use

The index is intended as a research and decision-support tool for comparing disclosed AI adoption signals. It should not be used as the sole basis for investment decisions, regulatory assessments, or definitive judgments about a firm's AI capabilities.

Future improvements should include independent held-out evaluation, broader coverage of underrepresented categories, additional filing sources where permitted, and continued human review.
