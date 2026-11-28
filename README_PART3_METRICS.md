# Part 3 — Metrics Aggregation Handoff

## Files
- `part3_calculate_metrics.py` → copy to `src/part3_calculate_metrics.py`.
- `test_part3_calculate_metrics.py` → copy to `tests/test_part3_calculate_metrics.py`.
- `document_coverage_template.csv` and `investment_annotations_template.csv` are OPTIONAL examples. **Do not copy their example rows as real data.** Replace them with verified rows if your team supplies coverage and investment annotations.

## Required files already in your project

- `outputs/part2/ai_passages.csv` (`passage_id`, `firm_id`, `quarter`, `dup_of`, `text`)
- `outputs/part3/ai_classifications_final.csv` (`passage_id`, `status`, `category`, `framing`, `specificity`, `evidence_quote`)
- `data/taxonomy.csv` (`category_id`, `allowed_framing`)

`ai_classifications_final.csv` is the **59/59 successfully classified version**, not the partial batch file with the earlier 429 errors. If yours is called `ai_classifications.csv`, either rename/copy the finalized file or supply `--classifications`.

## Run in PowerShell from `adopt-ai-index/`

```powershell
python -m pytest -q tests/test_part3_calculate_metrics.py
python src/part3_calculate_metrics.py
```

Outputs:
- `outputs/part3/firm_period_metrics.csv`
- `outputs/part3/metric_quality_issues.csv`

Run with your own paths if needed:

```powershell
python src/part3_calculate_metrics.py --classifications outputs/part3/ai_classifications.csv
```

The script does not call Gemini or OpenAI and does not spend API credits.

## Scoring decisions and limitations (read before publishing)

| Metric | Rule | Status with existing CSVs |
|---|---|---|
| Category Breadth | Number of distinct C01–C10 categories with a `plan` or `use` claim divided by 10 × 100 | Computable, **provisional** until case deduplication and coverage review |
| Specificity | Mean specificity of qualifying business-use cases, mapped `(mean - 1)*25` | Computable as passage-level proxy; not independently verified |
| Actual Deployment | Share of qualifying business-use cases labeled `use` × 100 | Computable as passage-level proxy; **not** a pilot=0.5 maturity score |
| AI Mention Density | Qualified adoption **sentences** / all document sentences ×1000; pilot 0–100 reference of 10/1000 | Missing without verified document-level counts |
| Investment Signal | 0/50/100 only from separately verified investment annotation (`none`/`announced`/`documented`) | Missing without separately verified labels |

### Critical conventions

1. `C00` and `C12` must be `talk`, and `C00` must have specificity 1; invalid labels are reported in quality issues.
2. `C11` identifies corporate AI strategy/capability signals; it is **not counted as a specific business-use category** for the C01–C10 breadth denominator. Some C11 passages may be investment candidates, but C11 alone is **not proof of spending**.
3. `talk` is excluded from deployment and business-use specificity aggregation. `plan` includes both future plans and pilots in the existing team's rubric; we **cannot** infer a universal 0.5 pilot stage from it. `use` means operational claim by the reporting firm.
4. `use_case_id` is not present in the existing classifier outputs. Without vetted stable use-case IDs, the script uses one passage = one provisional use-case proxy and marks this in `quality_flags`. Repeated passages may still discuss the same use case. For reliable metric values, provide stable `use_case_id` in either classification or extracted passage rows.
5. A claim labeled FY2023 stays **FY2023**, not Q4. Even `2024Q4` is marked `quarter_label_unverified` until source-period alignment is checked.
6. Missing source coverage / no investment annotation is **not equivalent to zero AI adoption or spending**.
7. The script intentionally **does not** calculate the Part 4 composite weighted index. It exports component metrics for the Part 4 team.
8. The script only performs offline schema and arithmetic checks; actual coding accuracy, Cohen's Kappa, source coverage, source-specific normalization, and weighting validation remain pending.

## Optional verified inputs

### `outputs/part3/document_coverage.csv`

Must contain these columns:

`firm_id,period,coverage_status,total_document_sentences,qualified_ai_sentences`

- `coverage_status` must be `complete` before density is calculated.
- Sentence counts must come from a documented, consistent upstream extraction and sentence-segmentation method. **Do not** substitute `n_passages` for `qualified_ai_sentences` or estimate document size from AI passages.
- `period` must match the `quarter` string in the actual Part 2 data exactly.

### `outputs/part3/investment_annotations.csv`

Must contain these columns:

`firm_id,period,investment_stage,evidence_id`

- `investment_stage`: `none`, `announced`, `documented`, or `unknown`.
- `announced` and `documented` require a nonempty evidence ID pointing to the reviewed source.
- `none` can yield 0 only when `document_coverage.csv` marks the source corpus as `complete`.
- `unknown` is missing and must never be converted to 0.

## Important methodological decision before Part 4

The earlier draft Part 3 methodology used a **five-category** pilot taxonomy and a pilot-weighted score; the current team taxonomy has **10 concrete business-use categories (C01–C10)** plus C11/C12/C00. Before Part 4 uses these scores, update the methodology document and obtain team sign-off on the category denominator and the deployment definition. The raw/normalized metrics are supplied without claiming a validated firm-level AI Adoption Index.
