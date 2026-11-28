# Part 4: status and handoff (Nov 28)

## Done
- [x] **Primary index**: five 0–100 metrics with **Part 3's final rules** (C's `src/part3_calculate_metrics.py`, Nov 28) + client-informed weights (.30/.25/.20/.15/.10) and an equal-weight index, per firm × fiscal year (`src/p4_client_index.py`)
- [x] A test feeds the same evidence through C's `metric_rows()` and checks Part 4's breadth, specificity, deployment and density match exactly (`tests/test_client_index.py`)
- [x] Rules: business-use evidence only (C01–C10, plan/use, verified quote; C11, C12, C00 never count), breadth ÷ 10, deployment = share "use", one use case per passage unless `use_case_id` is given, missing ≠ zero, provisional rows kept out of headline comparisons, annual stays annual
- [x] Investment read from C's `outputs/part3/investment_annotations.csv` when it exists (announced/documented need an evidence_id; "none" = 0 only with complete coverage); until then its 15% is re-spread, flagged
- [x] Spec handoff check as a test: 60/80/75/50/100 → **70.75** and **73.00**
- [x] Outputs: `firm_quarter_index.csv`, `evidence_library.csv`, `source_coverage.csv`, `peer_averages.csv`, `client_index_sensitivity.csv`, `mentions_vs_use.csv`, `dashboard_data.json`
- [x] Total sentences for all 40 10-Ks (`data/tenk_lengths.csv`), measured with Person A's sentence splitter
- [x] `score_firm(firm_id, labels_csv_path)` for Person A's agent
- [x] Works on the merged branches (A's agent + C's classifier + B's taxonomy v1.0); **28 tests pass** (`python -m pytest -q part4/tests`)

## Before the presentation
- [x] Re-run on Person A's official 278 labels (Nov 28): results in `out_10k/`, README section updated.

To re-run (e.g. if A re-labels), with A's `outputs/agent/agent_labels.csv` and `outputs/agent/ai_passages.csv` in place:
   ```bash
   python part4/src/p4_from_agent.py --root . --out-dir part4/out_10k
   python part4/src/p4_from_agent.py --root . --out-dir part4/out_10k_off --guardrails off
   python part4/src/p4_results.py --out-dir part4/out_10k
   ```
1. If the numbers change, update the Results and Robustness sections from `out_10k/results/` and `client_index_sensitivity.csv`.
2. Send the new `out_10k/dashboard_data.json` to E (use `client_index` for headline scores, `evidence_library` for the quotes behind them).
3. Give C the with/without guardrails index (`out_10k` vs `out_10k_off`).

## Open with C
- Minimum-evidence rule: every non-zero score currently rests on one sentence.
- Investment annotations and stable use_case_ids (both optional inputs Part 4 already reads).
