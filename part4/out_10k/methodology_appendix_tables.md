# Methodology appendix - generated tables

*Generated 2026-11-28 by src/p4_appendix.py. Do not edit by hand; re-run the pipeline.*

## A1. Settings

| Setting | Value |
|---|---|
| Unit of analysis | firm x sector x quarter (plus a cross-sector 'all' score per firm x quarter) |
| Date basis | period |
| Window | trailing 4 quarters |
| Baseline | 2021Q1-2022Q4 |
| Baseline frozen on | 2026-11-28 |
| Baseline config hash | 5f60a332da46 |
| Normalization | baseline_z, |z| clipped at 4.0, SD floor 1.0 x full-sample SD, sectors with < 5 baseline obs borrow the all-firm baseline |
| Scale | index = 100 + 10 x composite z |
| Missing components | weights re-normalized over available components; no score if coverage < 0.5 |
| Default weights | equal |


## A2. Components

| Component | Metric column(s) | Direction | Definition |
|---|---|---|---|
| density | density_* | 1 | log(1 + AI sentences per 100k characters of the 10-K), C00 false positives removed |
| use_breadth | use_breadth | 1 | Distinct application categories (C01-C10, C13) with at least one passage framed 'use' |
| use_share | use_share | 1 | Share of the firm's own AI passages (excl. C00) framed 'use' |
| specificity | specificity | 1 | Mean 1-5 specificity of 'use' passages (0 if none) |
| deployed_share | deployed_share | 1 | use / (use + plan): how much concrete AI talk is already in operation |
| persistence | persistence | 1 | Share of last year's use categories still in use this year |
| tone | tone | 1 | Mean tone (-1 risk-framed .. +1 opportunity-framed). Reported; weight 0 by default |


## A3. Weight schemes (as run; PCA weights are estimated)

| scheme | density | use_breadth | use_share | specificity | deployed_share | persistence | tone |
|---|---|---|---|---|---|---|---|
| equal | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 |
| equal_incl_tone | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| substance_heavy | 0.50 | 1.00 | 1.50 | 2.00 | 1.50 | 1.50 | 0.00 |
| mentions_only | 1.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |


## A4. Baseline parameters - scope 'all'

Baseline quarters used: ['2021Q1', '2022Q4']


| metric | n | mean | sd | full_sd | note |
|---|---|---|---|---|---|
| density_10-K | 16 | 0.0554 | 0.143 | 0.532 | sd_floored |
| deployed_share | 16 | 0 | 0 | 0.423 | sd_floored |
| persistence | 0 |  |  | 0 | too_few_baseline_obs |
| specificity | 16 | 0 | 0 | 1.21 | sd_floored |
| tone | 0 |  |  |  | too_few_baseline_obs |
| use_breadth | 16 | 0 | 0 | 0.385 | sd_floored |
| use_share | 16 | 0 | 0 | 0.107 | sd_floored |


Sector scopes with fallbacks: **asset_mgmt**: density_10-K (sd_floored), deployed_share (sd_floored), persistence (borrowed_all), specificity (sd_floored), tone (borrowed_all), use_breadth (sd_floored), use_share (sd_floored); **retirement**: density_10-K (sd_floored), deployed_share (sd_floored), persistence (borrowed_all), specificity (sd_floored), tone (borrowed_all), use_breadth (sd_floored), use_share (sd_floored); **bank**: density_10-K (borrowed_all), deployed_share (borrowed_all), persistence (borrowed_all), specificity (borrowed_all), tone (borrowed_all), use_breadth (borrowed_all), use_share (borrowed_all); **insurance**: density_10-K (sd_floored), deployed_share (sd_floored), persistence (borrowed_all), specificity (sd_floored), tone (borrowed_all), use_breadth (sd_floored), use_share (sd_floored); **broker_wealth**: density_10-K (sd_floored), deployed_share (sd_floored), persistence (borrowed_all), specificity (sd_floored), tone (borrowed_all), use_breadth (sd_floored), use_share (sd_floored)


## A5. Diagnostics

| Check | Value | Note |
|---|---|---|
| Cronbach's alpha (core components) |  | 0 complete firm-quarters |
| Firm-quarters scored | 1 |  |
| Firm-quarters below coverage threshold | 0 |  |
| Mean index, baseline quarters | 100 | should be close to 100 |
| Mean index, 2025Q4 | 114 |  |


Component availability (share of firm-quarters): density 100%, use_breadth 100%, use_share 100%, specificity 100%, deployed_share 100%, persistence 0%, tone 0%


## A6. Component correlations (pairwise, all firm-quarters)

|  | density | use_breadth | use_share | specificity | deployed_share | persistence | tone |
|---|---|---|---|---|---|---|---|
| density | 1.00 | 0.37 | 0.06 | 0.34 | 0.34 |  |  |
| use_breadth | 0.37 | 1.00 | 0.67 | 0.83 | 0.85 |  |  |
| use_share | 0.06 | 0.67 | 1.00 | 0.82 | 0.82 |  |  |
| specificity | 0.34 | 0.83 | 0.82 | 1.00 | 0.99 |  |  |
| deployed_share | 0.34 | 0.85 | 0.82 | 0.99 | 1.00 |  |  |
| persistence |  |  |  |  |  |  |  |
| tone |  |  |  |  |  |  |  |


## A7. Sensitivity of the index to design choices (vs. default)

| variant | kind | n_firm_quarters | xs_spearman_mean | xs_spearman_min | ts_pearson_mean | mean_abs_rank_shift | max_abs_rank_shift | top2_overlap_2025Q4 |
|---|---|---|---|---|---|---|---|---|
| equal_incl_tone | weight scheme | 40 | 1 | 1 | 1 | 0 | 0 | 2/2 |
| substance_heavy | weight scheme | 40 | 0.976 | 0.905 | 0.999 | 0.2 | 2 | 1/2 |
| mentions_only | weight scheme | 40 | 0.624 | -0.071 | 0.913 | 1.05 | 6 | 1/2 |
| drop density | leave one out | 40 | 0.847 | 0.781 | 0.998 | 1.27 | 3 | 1/2 |
| drop use_breadth | leave one out | 40 | 0.971 | 0.857 | 0.997 | 0.15 | 3 | 1/2 |
| drop use_share | leave one out | 40 | 0.986 | 0.929 | 0.999 | 0.1 | 2 | 2/2 |
| drop specificity | leave one out | 40 | 0.995 | 0.976 | 0.999 | 0.05 | 1 | 2/2 |
| drop deployed_share | leave one out | 40 | 1 | 1 | 0.999 | 0 | 0 | 2/2 |
| drop persistence | leave one out | 40 | 1 | 1 | 1 | 0 | 0 | 2/2 |
| baseline_minmax | normalization | 40 | 0.99 | 0.976 | 0.997 | 0.1 | 1 | 2/2 |
| pooled_z | normalization | 40 | 1 | 1 | 1 | 0 | 0 | 2/2 |


## A8. Coverage by firm

| firm_id | first_quarter | last_quarter | quarters | scored | mean_coverage |
|---|---|---|---|---|---|
| bac | 2021Q4 | 2025Q4 | 5 | 5 | 0.83 |
| blk | 2021Q4 | 2025Q4 | 5 | 5 | 0.83 |
| jpm | 2021Q4 | 2025Q4 | 5 | 5 | 0.83 |
| met | 2021Q4 | 2025Q4 | 5 | 5 | 0.83 |
| pfg | 2021Q4 | 2025Q4 | 5 | 5 | 0.83 |
| schw | 2021Q4 | 2025Q4 | 5 | 5 | 0.83 |
| trow | 2021Q4 | 2025Q4 | 5 | 5 | 0.83 |
| voya | 2021Q4 | 2025Q4 | 5 | 5 | 0.83 |


## A9. Input files (for exact reproduction)

| File | SHA-256 (first 16) |
|---|---|
| agent_labels.csv | a9e2858bb47ea68e |
| ai_passages.csv | ffcacc59719a06c6 |
| tenk_manifest.csv | 8480ca02ef970f11 |
