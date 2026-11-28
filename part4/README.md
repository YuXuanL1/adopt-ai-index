# Part 4: Constructing the AI Adoption Index

This turns the Part 2 passages (and the Part 3 labels, once they exist) into a quarterly, refreshable index for each firm and sector, with peer averages, a sensitivity analysis and auto-generated appendix tables.

```
EDGAR / manual sources ──► documents.csv ─┐
Part 2 ai_passages.csv ───────────────────┼──► p4_metrics ──► firm_quarter_metrics.csv ──► p4_index ──► index files ──► Part 5 dashboard
Part 3 passage_labels.csv ────────────────┘                    evidence_map.csv (drill-down)        p4_sensitivity, p4_appendix
```

## Run it

```bash
python -m pip install -r requirements.txt

# convert the team's Part 1 outputs (manifest + firm universe) into Part 4 inputs
python src/p4_import_part1.py --project ../ai_adoption_index --passages ../ai_passages.csv
#   -> data/documents.csv and data/firms_team.csv; then use --documents data/documents.csv --firms data/firms_team.csv

# whole quarterly cycle (metrics -> index -> sensitivity -> appendix -> vintage)
python src/p4_refresh.py --passages ../outputs/part2/ai_passages.csv \
    --labels data/passage_labels.csv --documents data/documents.csv \
    --firms data/firms.csv --out-dir out

# while labels / manifest are still missing (provisional, density only):
python src/p4_refresh.py --passages ../outputs/part2/ai_passages.csv --firms data/firms.csv \
    --out-dir out --allow-unlabelled --baseline-first-n 4 --min-coverage 0

# backfill EDGAR filings back to late 2020 (needs network)
export SEC_USER_AGENT="CMU AI Index project you@andrew.cmu.edu"
python src/p4_backfill_edgar.py --firms data/firms.csv --manifest data/documents.csv --start 2020-10-01 --download

# one JSON file with everything the dashboard (Part 5) needs
python src/p4_dashboard_export.py --out-dir out --passages ../ai_passages.csv

python -m pytest -q tests        # 11 tests, including the "refresh does not rewrite history" test
```

Each step also runs on its own (`p4_metrics.py`, `p4_index.py`, `p4_sensitivity.py`, `p4_appendix.py`). `p4_import_part1.py` converts Part 1's `edgar_manifest.csv` and `firm_universe.csv` into Part 4 inputs; `p4_dashboard_export.py` writes `dashboard_data.json` for the dashboard. Every setting is in `config/index_config.yaml`, with the reason for each one written next to it.

## What Part 4 needs from the rest of the team

| From | File | Columns | Status |
|---|---|---|---|
| Part 2 | `ai_passages.csv` | as produced now | ✅ have it (JPM only) |
| Part 2/3 | `passage_labels.csv` | `passage_id, category (C00–C12), specificity (1–5), framing (deployed/planned), tone (-1..1 or pos/neg/neu)` | ❌ template prefilled with the 147 unique JPM passages: `data/passage_labels_TEMPLATE_jpm.csv` |
| Part 1 | `documents.csv` | **every** downloaded document, including ones with no AI hit: `firm_id, accession, file, form, filing_date, n_chars` | ✅ build it from Part 1's `edgar_manifest.csv` with `p4_import_part1.py` (below) |
| Part 1.5 | `firms_team.csv` | the team's firm universe and final sector tags | ✅ also built by `p4_import_part1.py` from `firm_universe.csv` |
| Everyone | more firms | the same Part 2 extractor run on the firms in `data/firms.csv` | ❌ JPM only |

Without labels, only the density component exists. Without the manifest, density is overstated because documents with no AI hits are missing from the denominator. The code warns about both and still runs.

## Design decisions (the six Part 4 items)

**1. Unit of analysis is firm × sector × quarter.** Each firm gets a cross-sector score (scope `all`) and one score per sector tag, measured against that sector's peers. A multi-tagged firm like Fidelity therefore has both a retirement score and an asset-management score. Peer averages are equal-weighted means of the sector scores. The retirement-only view is just `sector == "retirement"`.

**Time.** A document counts in the quarter it was **filed** (point-in-time, no look-ahead). Each quarter covers a **trailing four-quarter window**. Most AI text sits in annual documents (the 10-K, proxy and annual report hold 160 of JPM's 165 passages), so a single-quarter window would swing wildly from one quarter to the next. The trailing window works like trailing-twelve-month earnings.

**2. Normalization uses a frozen baseline z-score.** Each metric is z-scored against the **2021Q1–2022Q4 baseline** (pre-ChatGPT), then |z| is clipped at 4. Two reasons for this design:

- *Not* re-standardizing each quarter matters. Per-quarter z-scores force the average to 0 every quarter, which erases the adoption trend the index exists to show.
- The baseline parameters are frozen to a file, so a refresh never rewrites history. A test checks this: after adding three quarters, 0 of 272 earlier values changed.

Other choices:

- Density is z-scored **within each document type** and then averaged, so a 10-K never competes with a press release.
- When the baseline SD is nearly zero (few firms named AI uses in 2021), the scale is floored at 25% of the full-sample SD so later z-scores don't explode.
- Sectors with fewer than 5 baseline observations borrow the all-firm baseline.
- Min-max scaling and pooled z are implemented and compared in the sensitivity analysis.

**3. Weighting starts with equal weights over six components:**

- density
- use breadth
- use share (use vs. talk, from the taxonomy's C01–C10 vs. C11–C12 split)
- specificity
- deployed share
- persistence

Tone is reported but given weight 0, because it measures how a firm *frames* AI, not how much it adopts. A firm that writes careful risk factors shouldn't score lower.

Missing components are handled by re-weighting over the available ones. A firm-quarter with less than 50% of the weight available gets no score; private firms often lack 10-K text, and this is how they are treated. Alternative schemes are tested in `sensitivity.csv`:

- substance-heavy
- PCA-estimated
- mentions-only
- leave-one-component-out

The sensitivity file reports cross-sectional Spearman correlation, rank shifts and top-5 overlap for each.

**4. Backfill.** `p4_backfill_edgar.py` lists every 10-K, 10-Q, earnings 8-K (item 2.02), DEF 14A and ARS from the EDGAR submissions API, including the older pages. It follows SEC fair access: a declared User-Agent and about 8 requests per second. It downloads what's missing and writes `coverage_report.csv` against the targets (8+ scoreable quarters, 12+ for retirement firms). **Start at 2020-10-01** so the 2021–22 baseline has full trailing windows. JPM's data currently starts in 2024, which gives only 8 scoreable quarters, all after ChatGPT.

**5. Refresh.** See `REFRESH.md`. `p4_refresh.py` runs the whole cycle and saves an immutable vintage. It compares each vintage with the previous one and logs any historical value that moved.

**6. Methodology appendix.** `p4_appendix.py` writes `methodology_appendix_tables.md` on every run, containing:

- every setting
- baseline parameters and their fallbacks
- weights
- Cronbach's alpha and component correlations
- sensitivity results
- coverage
- SHA-256 hashes of the input files

The prose appendix explains *why*; these tables record exactly *what* was run.

## Outputs (`out/latest/`)

| File | Use |
|---|---|
| `index_firm_quarter.csv` | Headline index per firm × quarter, plus component z-scores and coverage (dashboard trend lines, radar chart) |
| `index_firm_sector_quarter.csv` | Index within each sector peer group |
| `peer_groups.csv` | Peer mean, median and n per sector × quarter |
| `index_all_schemes.csv` | Index under every weight scheme (a dashboard toggle) |
| `firm_quarter_metrics.csv` | Raw metrics before normalization |
| `evidence_map.csv` | Firm × quarter → passage_ids behind each value (dashboard drill-down) |
| `sensitivity.csv`, `diagnostics.json`, `component_correlations.csv` | Robustness |
| `baseline_params.json` | The frozen baseline. Don't delete it casually |
| `to_label.csv` | Passages still needing Part 3 coding |
| `dashboard_data.json` | Everything the Part 5 dashboard needs in one file (from `p4_dashboard_export.py`) |

`example_outputs/synthetic/` is a full run on **fake** firms, for testing only; nothing in it describes a real company. `example_outputs/jpm_real/` is the first provisional run on the real JPM passages (density only, estimated document lengths). `example_outputs/jpm_real_with_manifest/` is the current one, using Part 1's filing list so filings with zero AI mentions count.

## Known limitations (also for the appendix)

- **Mentions ≠ use.** Every component measures what firms *say* in disclosures. The use/talk split, specificity and persistence are attempts to separate substance from talk, not proof of deployment. Validating against AI job postings or patents is the bonus track.
- **Uneven sources.** Private firms have only press releases and Form ADV, so their scores rest on fewer components (see the `coverage` column).
- **Keyword recall.** AI uses described without an AI term are missed (inherited from Part 2).

## TP3: primary index = Part 3 rules + client weights

The **primary index** (`src/p4_client_index.py`, settings in `config/index_config_10k.yaml → client_index`):
- five 0–100 metrics computed with Part 3's final rules, the same arithmetic as `src/part3_calculate_metrics.py` (business-use categories C01–C10 only, breadth ÷ 10, deployment = share of use cases in use, one use case per passage unless a `use_case_id` is given). `tests/test_client_index.py` checks the match against Person C's code;
- investment from `outputs/part3/investment_annotations.csv` when it exists (else its weight is re-spread, flagged);
- a client-informed index (.30 / .25 / .20 / .15 / .10) and an equal-weight index;
- one row per firm × fiscal year in `out_10k/firm_quarter_index.csv`.

The spec's check (70.75 / 73.00) is an automated test. The z-score index described below is kept as the **peer-relative alternative** (spec section 10) and compared in `client_index_sensitivity.csv`. See `README_part4_section.md` for the write-up and `HANDOFF.md` for status.

## TP3: 10-K agent path (peer-relative z-score index)

For the final deliverable Part 4 reads Person A's agent outputs directly: **10-Ks only, FY2021–FY2025, 8 firms, one score per fiscal year**, with use measures taken from the agent's **talk / plan / use** labels (taxonomy v1.0). The five index components follow Part 3's final rules (`src/part3_calculate_metrics.py`); see `README_part4_section.md`.

```bash
# from the repo root (the folder that has agent/ and outputs/)
python part4/src/p4_from_agent.py --root . --out-dir part4/out_10k                    # official run
python part4/src/p4_from_agent.py --root . --out-dir part4/out_10k_off --guardrails off # for C's comparison
```

**The agent's `score_firm` tool:** `from part4 import score_firm` → `score_firm(firm_id, labels_csv_path)`. Person A's agent picks it up automatically (it shows as `real` in `summary.json`). It returns, per fiscal year:
- the use-weighted index and the mentions-only index,
- coverage and the component z-scores,
- counts of use / plan / talk / C00 passages, and labels dropped because their quote failed verification,

plus the peer average and the three most specific verified "use" quotes from the latest year.

| Setting (`config/index_config_10k.yaml`) | Choice | Why |
|---|---|---|
| Unit | firm × fiscal year (each year = that year's 10-K) | Only annual filings are in scope |
| Baseline | FY2021–FY2022 10-Ks, frozen on the first run with real labels | Pre-ChatGPT norm; refreshes never rewrite history |
| Density | log(1 + AI sentences per 100k characters), C00 removed | Counts are skewed; most FY2021–22 10-Ks have 0–2 AI sentences |
| Scale | 100 = FY2021–22 average; distance in full-sample SDs (frozen with the baseline) | The pre-ChatGPT baseline is nearly all zeros, so its own SD is tiny: with it, 9 of 40 firm-years hit the +4 cap and rankings vanished |
| Use share | use ÷ the firm's own AI passages (C00 excluded) | Mentions vs. real use |
| Deployed share | use ÷ (use + plan) | How much of the concrete AI talk is already running |
| Specificity | mean 1–5 of use passages | B's rubric |
| Use breadth | distinct categories (C01–C10, C13) with a use passage | Spread of real applications |
| Persistence | share of last year's use categories still used | Sustained use, not one-off claims |
| No AI passages in a 10-K | use measures = 0, not missing | "Nothing disclosed" is the lowest evidence, and the FY2021–22 baseline is full of such years |
| Unverified quote | label dropped (passage still counts for density) | Guardrail: no score rests on a quote that is not in the filing |

**Safeguard:** while the labels come from Person A's stand-in keyword classifier, every run writes `STAND_IN_LABELS_NOT_RESULTS.txt` and re-fits the baseline instead of freezing it. The first run on real LLM labels fits and freezes the baseline.

**Results and figures:** `python part4/src/p4_results.py --out-dir part4/out_10k` writes tables and three figures to `out_10k/results/`. Figure 3 (mentions vs. use) is saved as `..._PLACEHOLDER.png`, with a watermark, until real labels exist.

**Outputs (`out_10k/`):**
- `mentions_vs_use.csv`: the headline comparison
- `firm_year_metrics.csv`
- `index_firm_quarter.csv`: one row per fiscal year, labelled `YYYYQ4`
- `peer_groups.csv`
- `sensitivity.csv`
- `methodology_appendix_tables.md`
- `dashboard_data.json`: for Person E
