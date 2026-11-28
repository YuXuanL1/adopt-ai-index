## Part 4: Constructing the AI Adoption Index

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

### What's next

- Add annual reports and proxies, where most AI discussion happens.
- Add verified investment annotations and stable use-case IDs.
- Add a minimum-evidence rule and more retirement providers.
- Have the client review a sample of labels.
- Run a yearly refresh as new 10-Ks arrive (`part4/REFRESH.md`).

### Responsible AI (index-specific)

- **A low score is not evidence that a firm doesn't use AI,** and a high score is not proof that it does.
- **Every non-zero score links to verified quotes** (`evidence_library.csv`) that can be checked against the filing.
- **Source gaps are kept separate from "nothing disclosed"** (`source_coverage.csv`).
- **Labels whose quotes fail verification are excluded,** never guessed.
