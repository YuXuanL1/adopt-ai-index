# Quarterly refresh protocol (Part 4, item 5)

The index is refreshed **once per calendar quarter, about six weeks after the quarter ends**, which is when that quarter's filings have landed:

| Refresh date (approx.) | Quarter scored | What arrives during that quarter |
|---|---|---|
| mid-May | Q1 | 10-Ks (Feb), Q4 earnings 8-Ks (Jan) |
| mid-Aug | Q2 | Proxies (DEF 14A) and annual reports (ARS) (Apr), Q1 earnings 8-K, Q1 10-Q (May) |
| mid-Nov | Q3 | Q2 earnings 8-K (Jul), Q2 10-Q (Aug) |
| mid-Feb | Q4 | Q3 earnings 8-K (Oct), Q3 10-Q (Nov) |

Because the index uses **filing dates** (when the information became public) and a **trailing four-quarter window**, a quarter is final once it has ended. Late filings for a closed quarter are caught at the next refresh and logged in the history check below.

## Checklist

1. **Pull new filings.** Run `p4_refresh.py ... --backfill` or `p4_backfill_edgar.py --download`. Check `coverage_report.csv`: every firm should gain one scoreable quarter.
2. **Add non-EDGAR sources for private firms** (Vanguard, Fidelity, TIAA, Empower and others). Add new press releases and Form ADV brochures to the documents manifest by hand, with `n_chars`, then run the Part 2 extractor on them.
3. **Extract passages.** Run the team's Part 2 script, or pass `--extract-cmd`. Passage IDs are stable, so earlier passages keep their labels.
4. **Label only the new passages.** The refresh writes `to_label.csv` and stops if more than 10% of passages are unlabelled. Code category, specificity, framing and tone using the Part 2 codebook and Part 3 rubric. Reprints (`dup_of`) inherit their original's labels automatically.
   - **Each quarter, double-code a random 20 new passages** and report Cohen's kappa for specificity alongside the release. The rubric drifts if nobody checks it.
5. **Rebuild.** Run `p4_refresh.py`. It reuses the **frozen baseline** (`baseline_params.json`), so only new quarters get new values.
6. **Read `run_log.json` → `history_check`.** It compares the new run with the previous vintage. Values for past quarters should be unchanged. Any change must have a reason recorded in the release notes:
   - a late or amended filing,
   - a corrected label,
   - a firm added to the universe.
7. **Review the release.**
   - `diagnostics.json`: coverage and Cronbach's alpha
   - `sensitivity.csv`: whether rankings still hold under other weights
   - `methodology_appendix_tables.md`: regenerated automatically
8. **Publish.** Each run is saved to `out/vintages/<quarter>_<date>/`. Never edit a vintage. The dashboard reads `out/latest/`.

## When to re-baseline (a deliberate "index revision")

Run with `--rebaseline` only when the definition changes:

- a new taxonomy version that adds or merges categories,
- a change to the specificity rubric,
- a large change in the firm universe.

Re-baselining changes every historical value, so document it as a new index version (for example "v2, rebased 2027Q1") and keep the old vintages.

## Not re-run each quarter

- Taxonomy derivation (Part 2) is reviewed **annually**, or when a new sector joins.
- Weight schemes are fixed. The PCA weights are estimated on the baseline and therefore also fixed.
