# Methodology appendix - generated tables

*Generated 2026-11-11 by src/p4_appendix.py. Do not edit by hand; re-run the pipeline.*

## A1. Settings

| Setting | Value |
|---|---|
| Unit of analysis | firm x sector x quarter (plus a cross-sector 'all' score per firm x quarter) |
| Date basis | filing (quarter a document became public) |
| Window | trailing 4 quarters |
| Baseline | first 4 scored quarters per scope |
| Baseline frozen on | 2026-11-11 |
| Baseline config hash | d78b727e903e |
| Normalization | baseline_z, |z| clipped at 4.0, SD floor 0.25 x full-sample SD, sectors with < 5 baseline obs borrow the all-firm baseline |
| Scale | index = 100 + 10 x composite z |
| Missing components | weights re-normalized over available components; no score if coverage < 0.0 |
| Default weights | equal |


## A2. Components

| Component | Metric column(s) | Direction | Definition |
|---|---|---|---|
| density | density_* | 1 | AI-term hits per 100k chars, z-scored within each document type, then averaged |
| use_breadth | use_breadth | 1 | Distinct AI-use categories (C01-C10) named in the window |
| use_share | use_share | 1 | Share of the firm's own AI passages that describe a use (C01-C10) rather than talk (C11-C12) |
| specificity | specificity | 1 | Mean 1-5 specificity score of use passages |
| deployed_share | deployed_share | 1 | Share of use passages framed as deployed rather than planned |
| persistence | persistence | 1 | Share of last year's use categories still named this year |
| tone | tone | 1 | Mean tone (-1 risk-framed .. +1 opportunity-framed). Reported; weight 0 by default |


## A3. Weight schemes (as run; PCA weights are estimated)

| scheme | density | use_breadth | use_share | specificity | deployed_share | persistence | tone |
|---|---|---|---|---|---|---|---|
| equal | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 |
| equal_incl_tone | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| substance_heavy | 0.50 | 1.00 | 1.50 | 2.00 | 1.50 | 1.50 | 0.00 |
| mentions_only | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |


## A4. Baseline parameters - scope 'all'

Baseline quarters used: ['2024Q4', '2025Q3']


| metric | n | mean | sd | full_sd | note |
|---|---|---|---|---|---|
| density_10-K | 4 | 1.22 | 0.541 | 0.832 | too_few_baseline_obs |
| density_10-Q | 4 | 0 | 0 | 0.0411 | too_few_baseline_obs |
| density_8-K | 4 | 0 | 0 | 0.783 | too_few_baseline_obs |
| density_ARS | 4 | 3.6 | 0.0721 | 2.58 | too_few_baseline_obs |
| density_DEF14A | 4 | 4.65 | 2.8 | 2.27 | too_few_baseline_obs |
| deployed_share | 0 |  |  |  | too_few_baseline_obs |
| persistence | 0 |  |  |  | too_few_baseline_obs |
| specificity | 0 |  |  |  | too_few_baseline_obs |
| tone | 0 |  |  |  | too_few_baseline_obs |
| use_breadth | 0 |  |  |  | too_few_baseline_obs |
| use_share | 0 |  |  |  | too_few_baseline_obs |


Sector scopes with fallbacks: **asset_mgmt**: density_10-K (borrowed_all), density_10-Q (borrowed_all), density_8-K (borrowed_all), density_ARS (borrowed_all), density_DEF14A (borrowed_all), deployed_share (borrowed_all), persistence (borrowed_all), specificity (borrowed_all), tone (borrowed_all), use_breadth (borrowed_all), use_share (borrowed_all); **bank**: density_10-K (borrowed_all), density_10-Q (borrowed_all), density_8-K (borrowed_all), density_ARS (borrowed_all), density_DEF14A (borrowed_all), deployed_share (borrowed_all), persistence (borrowed_all), specificity (borrowed_all), tone (borrowed_all), use_breadth (borrowed_all), use_share (borrowed_all); **broker_wealth**: density_10-K (borrowed_all), density_10-Q (borrowed_all), density_8-K (borrowed_all), density_ARS (borrowed_all), density_DEF14A (borrowed_all), deployed_share (borrowed_all), persistence (borrowed_all), specificity (borrowed_all), tone (borrowed_all), use_breadth (borrowed_all), use_share (borrowed_all)


## A5. Diagnostics

| Check | Value | Note |
|---|---|---|
| Cronbach's alpha (core components) |  | 0 complete firm-quarters |
| Firm-quarters scored | 1 |  |
| Firm-quarters below coverage threshold | 0 |  |
| Mean index, baseline quarters | 100 | should be close to 100 |
| Mean index, 2026Q3 | 131 |  |


Component availability (share of firm-quarters): density 100%, use_breadth 0%, use_share 0%, specificity 0%, deployed_share 0%, persistence 0%, tone 0%


## A6. Component correlations (pairwise, all firm-quarters)

|  | density | use_breadth | use_share | specificity | deployed_share | persistence | tone |
|---|---|---|---|---|---|---|---|
| density |  |  |  |  |  |  |  |
| use_breadth |  |  |  |  |  |  |  |
| use_share |  |  |  |  |  |  |  |
| specificity |  |  |  |  |  |  |  |
| deployed_share |  |  |  |  |  |  |  |
| persistence |  |  |  |  |  |  |  |
| tone |  |  |  |  |  |  |  |


## A7. Sensitivity of the index to design choices (vs. default)

| variant | kind | n_firm_quarters | xs_spearman_mean | xs_spearman_min | ts_pearson_mean | mean_abs_rank_shift | max_abs_rank_shift | top1_overlap_2026Q3 |
|---|---|---|---|---|---|---|---|---|
| equal_incl_tone | weight scheme | 8 |  |  | 1 | 0 | 0 | 1/1 |
| substance_heavy | weight scheme | 8 |  |  | 1 | 0 | 0 | 1/1 |
| mentions_only | weight scheme | 8 |  |  | 1 | 0 | 0 | 1/1 |
| drop density | leave one out | 0 |  |  |  |  |  |  |
| drop use_breadth | leave one out | 8 |  |  | 1 | 0 | 0 | 1/1 |
| drop use_share | leave one out | 8 |  |  | 1 | 0 | 0 | 1/1 |
| drop specificity | leave one out | 8 |  |  | 1 | 0 | 0 | 1/1 |
| drop deployed_share | leave one out | 8 |  |  | 1 | 0 | 0 | 1/1 |
| drop persistence | leave one out | 8 |  |  | 1 | 0 | 0 | 1/1 |
| baseline_minmax | normalization | 8 |  |  | 0.99 | 0 | 0 | 1/1 |
| pooled_z | normalization | 8 |  |  | 0.978 | 0 | 0 | 1/1 |


## A8. Coverage by firm

| firm_id | first_quarter | last_quarter | quarters | scored | mean_coverage |
|---|---|---|---|---|---|
| jpm | 2024Q4 | 2026Q3 | 8 | 8 | 0.17 |


## A9. Input files (for exact reproduction)

| File | SHA-256 (first 16) |
|---|---|
| ai_passages.csv | e78ed96105331c31 |
| documents.csv | 5e3ba00c51c424d8 |
| firms_team.csv | 7254b0461896bf47 |
