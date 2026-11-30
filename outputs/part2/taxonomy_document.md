# AI-Use Categorization Taxonomy — v1.0 - frozen 2026-11-27

_Generated 2026-11-28 by `src/part2_taxonomy_doc.py` from `data/taxonomy.csv` and `data/taxonomy_starter_crosswalk.csv`. Edit those files and re-run; do not edit this document by hand._

> **Status.** Frozen codebook; rules confirmed on the 10-K gold set (`eval/gold_labels.csv`). First drafted from all filings on disk (sample not frozen yet) for **JPM** only. Rules and examples were then checked against the 10-Ks of the eight TP3 firms.

## 1. Purpose and unit of analysis

The taxonomy classifies **AI passages** — a sentence that mentions AI plus one sentence either side, merged when hits are close — taken from SEC filings. Each passage gets **one** category: what the AI is used for. It is built to separate firms *using* AI from firms *talking about* AI, so it has two kinds of category:

- **AI-use categories** (C01, C02, C03, C04, C05, C06, C07, C08, C09, C10): the passage names a business function where the firm applies AI.
- **Non-use categories** (C11, C12, C00): AI is mentioned, but no specific use is the subject — strategy and spending, risks and governance, or text that is not about the firm's own AI at all. These are kept, not discarded, so later parts can measure how much AI text is talk rather than use.

Besides the category, each passage gets two more labels: **framing** — whether the firm only *talks* about AI, *plans* it, or *uses* it (section 6) — and **specificity**, 1–5 (section 7). The category says what the passage is about; framing says how real the firm claims it is.

## 2. How it was built

1. **Documents.** Filings already downloaded in Part 1 (10-K, 10-Q, earnings 8-K, proxy DEF 14A, annual report ARS). AI terms were found in 14 documents.
2. **Passages.** A keyword list (`data/ai_keywords.csv`) found 165 AI passages; 147 remain after removing repeated text (e.g. the annual report reprinting the 10-K). Unique passages by form: 10-K 19, 8-K 2, ARS 88, DEF 14A 38.
3. **Open coding.** Unique passages were read and their AI use described in free text before any category list was applied. For this draft that pass was done with AI assistance; the team's own open coding (`outputs/part2/archive/draft_jpm_all_forms/open_coding_sheet.csv`) is the check on it.
4. **Grouping.** Similar uses were grouped into categories, then compared with the assignment's starter list: categories were kept, merged, split, or added when the filings required it (section 8). Uses with no supporting passage were not adopted (section 9).
5. **Rules.** Each category got inclusion/exclusion rules written from the boundary cases met in coding, and 2–3 paraphrased examples cited to the filing, page/section and passage id.
6. **10-K check.** The TP3 scope is the 10-K only. The 10-Ks of the eight TP3 firms (BAC, BLK, JPM, MET, PFG, SCHW, TROW, VOYA) gave 187 AI passages, 120 unique (`outputs/part2/ai_passages.csv`); the gold set (`eval/gold_labels.csv`) was sampled from them and the v1.0 rules were confirmed on it.

## 3. Categories at a glance

| ID | Category | AI use? | Allowed framing | Definition | Supporting passages |
|---|---|---|---|---|---|
| C01 | Fraud, financial crime & KYC | yes | talk, plan, use | AI used to detect or prevent fraud, screen transactions (sanctions/AML) and run know-your-customer due diligence. | 8 |
| C02 | Credit underwriting & decisioning | yes | talk, plan, use | AI used in deciding whether, how much and at what terms to lend (consumer, mortgage, card, commercial). | 4 |
| C03 | Risk management & modelling | yes | talk, plan, use | AI/ML used to measure, monitor or manage the firm's own market, credit, liquidity or operational risk, incl. valuation and stress-testing models and 'risk intelligence'. | 6 |
| C04 | Markets, trading & capital optimization | yes | talk, plan, use | AI used in trading, pricing, securities inventory, execution or optimizing the trading balance sheet and capital. | 3 |
| C05 | Advice, sales & personalization | yes | talk, plan, use | AI that decides or suggests what to offer or recommend to clients - delivered straight to clients (personalization, robo-advice, marketing) or through advisors and bankers (next-best-action and prospecting tools). | 10 |
| C06 | Customer service, onboarding & client tools | yes | talk, plan, use | AI used to serve clients' existing needs: contact-centre support, routing, faster onboarding, and AI features inside tools clients use themselves (e.g. cash-flow forecasting). | 5 |
| C07 | Operations & process automation | yes | talk, plan, use | AI used to run back- and middle-office processes: payments and trade processing, document handling, workflow, removing manual steps, operations productivity. | 6 |
| C08 | Software engineering | yes | talk, plan, use | AI used to write, test or maintain the firm's own software (coding assistants, developer tools). | 5 |
| C09 | Employee productivity, knowledge & HR | yes | talk, plan, use | General-purpose AI given to employees (LLM platforms, assistants, knowledge search, drafting/summarizing), plus AI used in HR processes such as training or recruiting. | 6 |
| C10 | Research & investment insights | yes | talk, plan, use | AI used to produce or speed up research and investment analysis: reading reports and documents, generating insights for investors or analysts. | 5 |
| C11 | AI strategy, investment & capability | no | talk, plan, use | Statements about the firm's AI ambition, spending, data/cloud readiness, AI talent and organization, number of use cases or overall AI value - with NO specific business use as the subject. | 14 |
| C12 | AI risk, governance & regulation | no | talk | Text about risks created by AI (failures, bias, misuse, AI-enabled attacks, workforce displacement, competition), AI regulation, and how the board and management oversee AI. | 14 |
| C00 | Not the firm's AI (incl. false positives) | no | talk | AI is mentioned, but the passage is not about the firm's own AI use, plans, strategy or governance - including keyword false positives where the matched word is not about AI at all. | 16 |

_Supporting passages = passages linked to the category while drafting; not a full count._

## 4. How to assign a category

Give each passage the **one** category it says most about. Work through these questions in order:

1. Is the passage about **this firm's own** AI (its use, plans, spending, risks or oversight)? If not — macro commentary, public policy, AI companies as clients, metaphors, glossary — code **C00**.
2. Does it name a **specific business use** of AI as its main subject? Code that use (**C01–C10**), even if strategy words appear around it. If several uses are named, pick the one described most.
3. Is it about **risks created by AI**, AI regulation or **oversight** of AI? Code **C12**.
4. Otherwise — ambition, budgets, data readiness, talent, use-case counts, rankings — code **C11**.
5. Then set **framing** (section 6) — it must be one the category allows — and **specificity** (section 7) for the claim about that category.

Judge only from the passage text. Automation, algorithms or models with **no AI term** in the passage are not AI. Boundary rules for each category are in section 5.

## 5. Category definitions

### C01 — Fraud, financial crime & KYC

**Definition.** AI used to detect or prevent fraud, screen transactions (sanctions/AML) and run know-your-customer due diligence.

**Include:**

- Fraud scoring or prediction
- Transaction or sanctions screening
- AML alert triage
- KYC/client due-diligence checks
- Identity verification done BY the firm with AI.

**Exclude:**

- AI-enabled attacks or identity fraud BY criminals (-> C12 risk).
- Speed or experience of account opening without a KYC/screening angle (-> C06).
- Cyber-defence with no fraud angle (no category yet - note it).

**Examples (paraphrased):**

1. The investment bank says AI has let it handle over twice as many transaction-screening reviews while cutting manual operator checks by half.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 64; passage jpm-2026-annual-ARS-1eecf2_
2. AI/ML in KYC work is credited with cutting unit costs by close to 40%, and with cheaper, more effective sanctions screening and fraud protection.  
   _Source: JPMorganChase 2024 Annual Report (ARS, filed 2025-04-07, acc. 0000019617-25-000326), PDF p. 73; passage jpm-2025-annual-ARS-9f9a95_
3. The consumer bank says its AI work started in risk areas such as fraud detection more than ten years ago.  
   _Source: JPMorganChase 2024 Annual Report (ARS, filed 2025-04-07, acc. 0000019617-25-000326), PDF p. 69; passage jpm-2025-annual-ARS-c34dea_

**Allowed framing:** talk, plan, use

**Relation to starter list:** Fraud detection & AML/KYC (kept; transaction screening from 'Compliance' moved here)

**Note for reviewers:** Strongest operational evidence in the sample: two passages state quantified results.

### C02 — Credit underwriting & decisioning

**Definition.** AI used in deciding whether, how much and at what terms to lend (consumer, mortgage, card, commercial).

**Include:**

- Underwriting models
- Credit decisioning
- Loan-origination AI
- Credit-line or pricing decisions on loans.

**Exclude:**

- 'Automatically decisioned' applications with no AI term in the passage (rules engines are not AI unless stated).
- Credit-RISK measurement of the existing book (-> C03).
- Insurance underwriting (no evidence in banks; add a sub-tag if insurers join).

**Examples (paraphrased):**

1. The consumer bank says it applies data and AI-enabled techniques to refine underwriting and credit decisions across its mortgage business.  
   _Source: JPMorgan Chase 2023 Annual Report (ARS, filed 2024-04-08, acc. 0000019617-24-000278), PDF p. 67; passage jpm-2024-annual-ARS-a71ca4_
2. Home Lending ties its spending on technology, data and AI to better sales and underwriting and faster time to market.  
   _Source: JPMorganChase 2024 Annual Report (ARS, filed 2025-04-07, acc. 0000019617-25-000326), PDF p. 68; passage jpm-2025-annual-ARS-aaca57_
3. The consumer bank describes predictive AI/ML in credit as a mature, established use case.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 59; passage jpm-2026-annual-ARS-461216_

**Allowed framing:** talk, plan, use

**Relation to starter list:** Underwriting (kept, narrowed to lending)

### C03 — Risk management & modelling

**Definition.** AI/ML used to measure, monitor or manage the firm's own market, credit, liquidity or operational risk, incl. valuation and stress-testing models and 'risk intelligence'.

**Include:**

- Risk measurement and stress testing with ML
- Model-risk frameworks that state the firm uses ML/AI models
- AI that flags operational or control issues early.

**Exclude:**

- Risks CAUSED BY AI (bias, AI failures, AI regulation -> C12).
- Fraud and screening (-> C01).
- Credit decisions on new loans (-> C02).
- Risk-factor text saying the firm's own AI models may fail (-> C12, talk).

**Examples (paraphrased):**

1. The pay narrative for a senior executive credits AI and ML with improving workflows and risk intelligence.  
   _Source: JPMorganChase 2025 Proxy Statement (DEF 14A, filed 2025-04-07, acc. 0000019617-25-000321), Executive compensation; passage jpm-2025-annual-DEF14A-5992a6_
2. Asset & Wealth Management says it uses AI in part to streamline processing and manage risk, alongside routine stress testing of client portfolios.  
   _Source: JPMorgan Chase 2023 Annual Report (ARS, filed 2024-04-08, acc. 0000019617-24-000278), PDF p. 79; passage jpm-2024-annual-ARS-d6cdd3_

**Allowed framing:** talk, plan, use

**Relation to starter list:** Risk management (kept; risks OF AI split out to C12)

**Note for reviewers:** Overlaps C12 in risk-factor text: ask 'is the firm using AI to manage risk (C03) or describing a risk that AI creates (C12)?'

### C04 — Markets, trading & capital optimization

**Definition.** AI used in trading, pricing, securities inventory, execution or optimizing the trading balance sheet and capital.

**Include:**

- Algorithmic or AI-assisted trading and execution
- Pricing
- Securities-financing inventory
- Capital/balance-sheet optimization in Markets.

**Exclude:**

- Client-facing recommendations from Markets data (-> C05).
- 'Algorithmic trading' with no AI term nearby (not AI unless stated).
- Research reports (-> C10).

**Examples (paraphrased):**

1. The 2023 letter says Prime Finance was starting to apply AI to manage the securities inventory held for clients while using the balance sheet more efficiently.  
   _Source: JPMorgan Chase 2023 Annual Report (ARS, filed 2024-04-08, acc. 0000019617-24-000278), PDF p. 73; passage jpm-2024-annual-ARS-bc8c3e_
2. By 2025 Prime Finance is described as using AI for inventory, sharper pricing, risk and capital efficiency.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 64; passage jpm-2026-annual-ARS-9be90e_
3. Listed AI use cases include tools that optimize how capital is used in the trading business.  
   _Source: JPMorganChase 2024 Annual Report (ARS, filed 2025-04-07, acc. 0000019617-25-000326), PDF p. 73; passage jpm-2025-annual-ARS-a5c7d4_

**Allowed framing:** talk, plan, use

**Relation to starter list:** Trading & execution (kept, broadened to capital optimization)

**Note for reviewers:** Thin evidence (3 passages); watch whether other banks support a separate category.

### C05 — Advice, sales & personalization

**Definition.** AI that decides or suggests what to offer or recommend to clients - delivered straight to clients (personalization, robo-advice, marketing) or through advisors and bankers (next-best-action and prospecting tools).

**Include:**

- Personalized offers and experiences
- Marketing targeting
- Pricing of products for customers
- Robo-advice
- Advisor/banker tools that surface client opportunities, prepare meetings or suggest ideas (e.g. Connect Coach, Sales Assist).

**Exclude:**

- Servicing an existing request (-> C06).
- Investment research for portfolio managers (-> C10).
- General employee GenAI tools not aimed at selling/advising (-> C09).

**Examples (paraphrased):**

1. Wealth advisors get AI tools (named Connect Coach and Sales Assist), and more than 80% of AWM front-office staff are said to use the firm's LLM Suite.  
   _Source: JPMorganChase 2024 Annual Report (ARS, filed 2025-04-07, acc. 0000019617-25-000326), PDF p. 76; passage jpm-2025-annual-ARS-4ea7a7_
2. Connect Coach reportedly reaches about 12,000 advisors with 25 specialized AI agents, pushing roughly a million tailored insights to help prospect and prepare client meetings.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 69; passage jpm-2026-annual-ARS-405104_
3. The consumer bank says its AI focus moved from cutting cost and risk toward revenue growth, with data used to personalize at scale.  
   _Source: JPMorgan Chase 2023 Annual Report (ARS, filed 2024-04-08, acc. 0000019617-24-000278), PDF p. 67; passage jpm-2024-annual-ARS-88c2aa_

**Allowed framing:** talk, plan, use

**Relation to starter list:** MERGES 'Client-facing advice' + 'Marketing': the filings discuss personalization, sales and advice together and rarely separate them

**Note for reviewers:** If coders keep splitting C05 into advice vs marketing, split it in v0.2.

### C06 — Customer service, onboarding & client tools

**Definition.** AI used to serve clients' existing needs: contact-centre support, routing, faster onboarding, and AI features inside tools clients use themselves (e.g. cash-flow forecasting).

**Include:**

- Chatbots / virtual assistants for customers
- Call prediction and routing
- Agent-assist in service
- Onboarding speed and experience
- AI features in client treasury or banking tools.

**Exclude:**

- KYC/screening checks during onboarding (-> C01).
- Tools that recommend products (-> C05).
- Internal employee assistants (-> C09).

**Examples (paraphrased):**

1. Service specialists are said to be supported by AI for predicting calls, giving real-time insights and routing calls intelligently.  
   _Source: JPMorgan Chase 2023 Annual Report (ARS, filed 2024-04-08, acc. 0000019617-24-000278), PDF p. 67; passage jpm-2024-annual-ARS-979411_
2. The commercial bank says it already applies AI to bring customers on board faster and to give clients more insight.  
   _Source: JPMorgan Chase 2023 Annual Report (ARS, filed 2024-04-08, acc. 0000019617-24-000278), PDF p. 69; passage jpm-2024-annual-ARS-27a5ef_
3. Corporate treasury clients are said to have a cash-flow-forecasting tool to help manage liquidity.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 64; passage jpm-2026-annual-ARS-9be90e_

**Allowed framing:** talk, plan, use

**Relation to starter list:** Customer service (kept, broadened with onboarding and client tools)

**Note for reviewers:** Passage 979411 also names fraud: apply the primary-use rule.

### C07 — Operations & process automation

**Definition.** AI used to run back- and middle-office processes: payments and trade processing, document handling, workflow, removing manual steps, operations productivity.

**Include:**

- Workflow automation with AI
- Eliminating manual processes with AI
- Document processing
- Reconciliation
- Operations-wide productivity targets tied to AI.

**Exclude:**

- Automation with NO AI term in the passage (RPA, 'automated' rules - not AI).
- Screening/KYC operations (-> C01).
- Software development (-> C08).

**Examples (paraphrased):**

1. A senior executive's pay narrative credits AI capabilities and workflow tools with removing manual processes and improving risk intelligence.  
   _Source: JPMorganChase 2025 Proxy Statement (DEF 14A, filed 2025-04-07, acc. 0000019617-25-000321), Executive compensation; passage jpm-2025-annual-DEF14A-c3ee31_
2. The consumer bank reports AI/ML value up almost 60% year on year and names Operations as the lead area, with a goal of over 40% gross productivity efficiency by 2030.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 59; passage jpm-2026-annual-ARS-672c24_
3. AWM mentions applying AI to streamline trade, transaction and money-movement processing.  
   _Source: JPMorgan Chase 2023 Annual Report (ARS, filed 2024-04-08, acc. 0000019617-24-000278), PDF p. 79; passage jpm-2024-annual-ARS-d6cdd3_

**Allowed framing:** talk, plan, use

**Relation to starter list:** Back-office/operations (kept)

**Note for reviewers:** Note 672c24: the 40% figure is a 2030 TARGET (not a realized result); the 60% figure is stated realized value.

### C08 — Software engineering

**Definition.** AI used to write, test or maintain the firm's own software (coding assistants, developer tools).

**Include:**

- AI coding assistants
- Developer-productivity figures
- GenAI in the software-development life cycle.

**Exclude:**

- Firm-wide GenAI platforms used for general tasks (-> C09).
- Tech spending or cloud migration with no AI use named (-> C11).

**Examples (paraphrased):**

1. Engineers are reported to gain roughly 10-20% productivity across the development life cycle from AI coding assistants.  
   _Source: JPMorganChase 2024 Annual Report (ARS, filed 2025-04-07, acc. 0000019617-25-000326), PDF p. 62; passage jpm-2025-annual-ARS-dfbffe_
2. More than nine in ten engineers in the investment bank are said to use AI code assistants.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 64; passage jpm-2026-annual-ARS-9be90e_
3. In 2024 the CEO named software engineering as one of the areas where the firm was exploring generative AI.  
   _Source: JPMorgan Chase 2023 Annual Report (ARS, filed 2024-04-08, acc. 0000019617-24-000278), PDF p. 19; passage jpm-2024-annual-ARS-d5b7f5_

**Allowed framing:** talk, plan, use

**Relation to starter list:** SPLIT from 'HR/internal productivity': coding is named often, has its own metrics, and shows a clear pilot -> deployment -> impact path

**Note for reviewers:** Nice evolution example for the index: exploring in 2024, a productivity figure in 2025.

### C09 — Employee productivity, knowledge & HR

**Definition.** General-purpose AI given to employees (LLM platforms, assistants, knowledge search, drafting/summarizing), plus AI used in HR processes such as training or recruiting.

**Include:**

- Enterprise GenAI/LLM platforms (e.g. LLM Suite)
- Employee assistants and agents
- Knowledge tools
- AI-delivered training (e.g. role plays)
- Recruiting with AI.

**Exclude:**

- Training employees ABOUT AI or hiring AI talent (-> C11: building capability, not using AI).
- Coding tools (-> C08).
- Tools whose purpose is selling/advising clients (-> C05).

**Examples (paraphrased):**

1. The firm says it gave its in-house generative AI platform, LLM Suite, to over 200,000 staff in 2024, inside a controlled environment that protects data.  
   _Source: JPMorganChase 2024 Annual Report (ARS, filed 2025-04-07, acc. 0000019617-25-000326), PDF p. 62; passage jpm-2025-annual-ARS-f707ca_
2. The firm says it recently launched an AI-powered Employee Assistant agent as a single place for staff to get help and complete tasks.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 52; passage jpm-2026-annual-ARS-cabfd5_
3. Private-bank advisor training now uses AI-driven role plays; practice volume rose while cost per advisor trained fell by about a quarter.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 68; passage jpm-2026-annual-ARS-9ae227_

**Allowed framing:** talk, plan, use

**Relation to starter list:** HR/internal productivity (kept minus coding)

**Note for reviewers:** In 9ae227 the cost drop is not attributed to AI alone.

### C10 — Research & investment insights

**Definition.** AI used to produce or speed up research and investment analysis: reading reports and documents, generating insights for investors or analysts.

**Include:**

- Research assistants
- Document/report summarization for investment decisions
- Insight-generation tools for portfolio managers or research staff
- Stewardship data analysis.

**Exclude:**

- Insights pushed to advisors to sell or deepen relationships (-> C05).
- Firm-level macro commentary about AI (-> C00).

**Examples (paraphrased):**

1. Asset Management introduced a proprietary generative tool (GPT-Insights) to speed up its investors' research process.  
   _Source: JPMorganChase 2024 Annual Report (ARS, filed 2025-04-07, acc. 0000019617-25-000326), PDF p. 76; passage jpm-2025-annual-ARS-ed64a6_
2. An investor AI assistant called Smart Monitor reportedly ranks and pushes insights in real time, cutting time-to-insight by about 80%.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 69; passage jpm-2026-annual-ARS-405104_
3. AWM describes an AI research capability covering about 90,000 securities and 22 million documents.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 69; passage jpm-2026-annual-ARS-4b8596_

**Allowed framing:** talk, plan, use

**Relation to starter list:** Research & analytics (kept, narrowed to research for investment decisions)

### C11 — AI strategy, investment & capability _(not an AI use)_

**Definition.** Statements about the firm's AI ambition, spending, data/cloud readiness, AI talent and organization, number of use cases or overall AI value - with NO specific business use as the subject.

**Include:**

- AI as a strategic priority
- AI budgets/investment
- Data and cloud 'for AI'
- AI teams, hires, Chief Data & Analytics Officer
- Training staff on AI
- Firm-wide use-case counts
- External AI rankings
- Firm-wide AI value claims.

**Exclude:**

- If a specific use is the main subject, code that use (C01-C10) even if strategy words appear.
- Risks/governance of AI (-> C12).

**Examples (paraphrased):**

1. The 10-K's workforce section lists AI among the topics of voluntary training offered to all employees - training ABOUT AI, so C11 (use).  
   _Source: JPMorganChase 10-K FY2025 (filed 2026-02-13, acc. 0001628280-26-008131), MD&A (Developing employees); passage jpm-2025Q4-10-K-0d3233_
2. After ten-plus years of ML/AI work, the firm states measurable value in credit, fraud and personalization alongside a roughly $19.8bn 2026 technology budget.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 52; passage jpm-2026-annual-ARS-ccdbd4_
3. The firm created a Chief Data & Analytics Officer role on its Operating Committee, citing how much it expects AI to shape the business.  
   _Source: JPMorgan Chase 2023 Annual Report (ARS, filed 2024-04-08, acc. 0000019617-24-000278), PDF p. 19; passage jpm-2024-annual-ARS-df0bdc_

**Allowed framing:** talk, plan, use

**Relation to starter list:** NEW - not in the starter list. Captures most 'hype' text, so the index can separate talk from use

**Note for reviewers:** Not an AI USE: exclude from use-category breadth in Part 3, but keep for mention density.

### C12 — AI risk, governance & regulation _(not an AI use)_

**Definition.** Text about risks created by AI (failures, bias, misuse, AI-enabled attacks, workforce displacement, competition), AI regulation, and how the board and management oversee AI.

**Include:**

- Risk factors about AI
- AI-enabled cyber or identity attacks by others
- AI regulation
- Board/committee oversight of AI
- Director AI expertise
- Shareholder engagement on AI
- Responsible-AI controls.
- Risk factors saying the firm's own AI-based models may fail or be inaccurate

**Exclude:**

- The firm USING AI to manage risk (-> C03) or fight fraud (-> C01).
- AI named only as an industry or competitive trend in a list, with no stated risk to the firm (-> C00).

**Examples (paraphrased):**

1. The risk factors warn that generative AI models may give incorrect or outdated output, release confidential information, reflect bias in their training data or infringe others' IP.  
   _Source: T. Rowe Price 10-K FY2024 (filed 2025-02-14, acc. 0001113169-25-000007), Item 1A Risk Factors; passage trow-FY2024-10-K-1a02c5_
2. The risk factors warn that criminals can use AI to create convincing false identities or manipulate verification checks - AI used by others.  
   _Source: JPMorganChase 10-K FY2024 (filed 2025-02-14, acc. 0000019617-25-000270), Item 1A Risk Factors; passage jpm-2024Q4-10-K-176cb7_
3. The 10-K describes the insurance regulators' model bulletin on insurers' use of AI systems and its adoption by states - AI regulation.  
   _Source: MetLife 10-K FY2024 (filed 2025-02-21, acc. 0001099219-25-000044), MD&A (Innovation and Technology); passage met-FY2024-10-K-cdda43_

**Allowed framing:** talk

**Relation to starter list:** NEW - not in the starter list. Regulation OF AI was folded out of 'Compliance & regulatory'

**Note for reviewers:** Always framing = talk: risk factors are legal boilerplate, not evidence of deployment, even when they imply the firm uses AI. Risk-factor wording repeats yearly - code the duplicate group once (dup_of).

### C00 — Not the firm's AI (incl. false positives) _(not an AI use)_

**Definition.** AI is mentioned, but the passage is not about the firm's own AI use, plans, strategy or governance - including keyword false positives where the matched word is not about AI at all.

**Include:**

- Macro/economic commentary (AI capex, AI energy demand)
- Public policy and geopolitics of AI
- The firm financing or researching AI COMPANIES as a market
- Third-party shareholder proposals
- Glossary entries
- Metaphors
- AI named only as an industry or competitive trend in a list, with no own AI activity and no stated effect on the firm (an explicit competitive risk to the firm is C12).

**Exclude:**

- Anything about the firm's own AI plans, spending, use or risks (C01-C12).

**Examples (paraphrased):**

1. The market review says stocks were lifted in 2024 by investor interest in companies expected to benefit from AI - macro commentary.  
   _Source: T. Rowe Price 10-K FY2024 (filed 2025-02-14, acc. 0001113169-25-000007), MD&A; passage trow-FY2024-10-K-58c3bc_
2. The regulatory section describes a U.S. outbound-investment program that covers sensitive sectors such as AI - public policy, not the firm's AI.  
   _Source: BlackRock 10-K FY2025 (filed 2026-02-25, acc. 0001193125-26-071966), MD&A (US Outbound Investment Regime); passage blk-FY2025-10-K-825c86_
3. The 10-K glossary defines the abbreviation AI - a glossary entry, kept so keyword false positives can be counted.  
   _Source: MetLife 10-K FY2024 (filed 2025-02-21, acc. 0001099219-25-000044), Glossary; passage met-FY2024-10-K-111057_

**Allowed framing:** talk

**Relation to starter list:** NEW - needed because these passages pass the keyword filter

**Note for reviewers:** Kept so the false-positive rate of the keyword list is measurable.

## 6. Framing: talk, plan or use

Framing records the status the firm **claims** for its AI — not whether the claim is true. Judge it for the coded category only.

### talk — Talk (AI mentioned; no claim of own use or concrete plan)

**Definition.** AI is mentioned, but the passage does not claim that the firm uses AI or has a concrete plan to: risks, regulation, competition, workforce effects, macro or societal commentary, governance and oversight, or general statements that AI matters.

**Decision rules.** Risk-factor and forward-looking-statement text is talk even when it implies the firm uses AI ('models, including those using AI, may not be effective'): it is legal boilerplate, not a claim about deployment. A general commitment with no named activity, resource or date ('we will deploy AI as we deploy all technology') is talk, not plan. AI used by others (criminals, competitors, clients) is talk. Category C12 and C00 passages are always talk. The own-model-failure rule applies when the firm's AI use appears only inside the risk clause ('models, including those using AI, may not be effective'). If a separate sentence states that the firm uses AI for a named business function ('we use models, including AI and machine learning, to support investment decisions'), code that function's category as use, even in Item 1A. A general use sentence with no function ('we use AI in our business') stays C12/talk.

**Cue phrases (hints, not rules):** could, may, risk, regulation, competitors, bad actors, we believe AI will, AI will transform

**Examples (paraphrased):**

1. The 10-K warns that if the firm fails to keep pace with technology such as generative AI, it could lose clients and market share to competitors.  
   _Source: JPMorganChase 10-K FY2025 (filed 2026-02-13, acc. 0001628280-26-008131), Item 1A Risk Factors; passage jpm-2025Q4-10-K-485837_
2. A risk discussion says the bank uses, and expects to expand, AI across its operations, then lists the risks of AI agents and third-party AI - a use claim inside risk text with no named function, so talk (C12).  
   _Source: Bank of America 10-K FY2025 (filed 2026-02-25, acc. 0000070858-26-000157), Notes to financial statements (section label from the extractor); passage bac-FY2025-10-K-6e35da_

### plan — Plan (concrete intention or work in progress)

**Definition.** The firm says it is exploring, piloting, testing or developing a specific AI application, or will launch one, or commits concrete resources (budget, team, target date) to future AI use - but does not claim the application is in operation yet.

**Decision rules.** Needs something concrete: a named activity or area ('exploring GenAI for software engineering'), a resource, or a date/target. A target ('more than 40% efficiency by 2030') is plan unless the passage also reports current use of AI for that category - then use. 'Starting to use', 'rolling out', 'has launched' are use, not plan. If the plan is only a vague hope for AI in general, it is talk.

**Cue phrases (hints, not rules):** exploring, piloting, testing, developing, building, plan to, will launch, going forward, by 2030, target, objective

**Examples (paraphrased):**

1. The consumer bank says that, going forward, it is building generative and agentic AI into the personalized interactions it has with customers.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 59; passage jpm-2026-annual-ARS-1035b1_
2. The CEO letter says that, beyond automating cash transfers, AI will eventually let clients predict their cash needs and upcoming bills - a named client function, with no date.  
   _Source: JPMorganChase 2025 Annual Report (ARS, filed 2026-04-06, acc. 0001628280-26-023927), PDF p. 21; passage jpm-2026-annual-ARS-275b33_

### use — Use (AI in operation)

**Definition.** The firm states that it currently uses, has deployed or has launched AI in an activity, or reports users, volume or results of AI in operation.

**Decision rules.** Present or past tense about the firm's own AI in operation ('we use', 'is used to', 'has rolled out', 'N employees use'). Vague claims still count ('we use AI across the firm' = use with specificity 1). If a passage mixes use and plan for the coded category, label use. Counts of users or use cases are use, not impact; specificity carries the detail. For C11, use means the capability activity itself is in place - training delivered, an AI academy available, an AI investment made and integrated - not that AI performs a task.

**Cue phrases (hints, not rules):** we use, uses, is used to, deployed, launched, rolled out, in production, employees use, resulted in

**Examples (paraphrased):**

1. The 10-K says the firm offers all employees voluntary training on topics including AI - a C11 capability activity already in place, so use.  
   _Source: JPMorganChase 10-K FY2025 (filed 2026-02-13, acc. 0001628280-26-008131), MD&A (Developing employees); passage jpm-2025Q4-10-K-0d3233_
2. The annual report says software engineers gain roughly 10-20% productivity across the development life cycle from AI coding assistants.  
   _Source: JPMorganChase 2024 Annual Report (ARS, filed 2025-04-07, acc. 0000019617-25-000326), PDF p. 62; passage jpm-2025-annual-ARS-dfbffe_

## 7. Specificity (1–5)

How much detail the passage gives about the coded category. Count only what is stated.

| Score | Label | Definition | Needs | Pattern |
|---|---|---|---|---|
| 1 | Generic | AI is mentioned with no business area or function. Also 1: AI is only one item in a list (laws, risks, technologies, trends) or appears in a generic keep-pace or adoption-failure risk, with no AI-specific area. | none | We use AI to improve our business. |
| 2 | Area named | Names the business area or purpose, but not what the AI actually does. In risk and governance text, the area is the domain the AI risk sits in (cyberattacks, model risk, AI governance) with no task the AI itself performs. AI used by attackers is area only unless the passage says what the AI does. | (a) | We apply AI in fraud prevention. |
| 3 | Concrete application | Says what the AI does in that area - a specific function or task. In risk text, 3 needs a function tied to the AI itself (AI models used to identify and mitigate risk; generative AI producing inaccurate content). A function stated only for models in general ('models may not be predictive') does not count. | (a) + (b) | Machine-learning models flag suspicious card transactions for analyst review. |
| 4 | Named tool or quantified deployment | A concrete application plus a named tool, model or vendor, or a number for scale (users, use cases, documents, volume). | (a) + (b) + (c) or (d) | [Named assistant] is used by [N] advisors to prepare client meetings. |
| 5 | Quantified outcome | States a measured result that the passage attributes to the AI (time, cost, revenue, error or productivity change). | (e) - usually with (a) + (b) | [Named tool] cut document review time by [X]%. |

Elements: (a) business area or purpose, (b) concrete function - what the AI does, (c) named tool, model or vendor, (d) number for scale (users, use cases, volume), (e) measured outcome attributed to AI. A target is not an outcome (max 4). C00 passages get 1. Patterns use placeholders, not real figures.

## 8. Changes from the starter list

| Starter category | v0.1 | Decision | Evidence in sample | Reason |
|---|---|---|---|---|
| Client-facing advice | C05 | merged | yes | Advisor tools and personalized recommendations appear (Connect Coach, Sales Assist); no robo-advice. JPM text discusses advice, sales and personalization together, so merged with Marketing |
| Portfolio construction/optimization | - | no evidence - not a v0.1 category | none | No passage describes AI in allocation or rebalancing. AWM AI text is about research and advisor tools (C10, C05). Re-test when asset managers / retirement firms are added |
| Trading & execution | C04 | kept (broadened) | yes (thin) | Prime Finance inventory, pricing and capital optimization. Broadened to 'capital optimization'; 'algorithmic trading' without an AI term is not counted |
| Risk management | C03 | kept (narrowed) | yes | ML in valuation/risk/stress-test models and 'risk intelligence'. Risks CAUSED by AI moved to new C12 |
| Fraud detection & AML/KYC | C01 | kept | yes (strongest) | Fraud prediction, transaction/sanctions screening, KYC - with quantified results |
| Compliance & regulatory | C01 / C12 | split - no stand-alone category | partial | No passage on AI for surveillance or regulatory reporting. Sanctions/transaction screening went to C01; regulation OF AI went to C12. Re-test with other banks |
| Back-office/operations | C07 | kept | yes | Manual-process elimination, operations productivity targets, trade/money-movement processing |
| Underwriting | C02 | kept (lending only) | yes | Mortgage and consumer credit decisioning. No insurance underwriting in a bank sample - add a sub-tag if insurers join |
| Customer service | C06 | kept (broadened) | yes | Call prediction/routing, faster onboarding, AI in client treasury tools. No customer chatbot named for JPM (expected for BAC's Erica) |
| Research & analytics | C10 | kept (narrowed) | yes | Research assistants and document insight tools for investors/analysts |
| HR/internal productivity | C08 + C09 | split | yes | Coding assistants are frequent and have their own metrics (C08). Enterprise GenAI platform, employee assistant, AI training role plays (C09) |
| Marketing | C05 | merged | yes | Personalization at scale and marketing use cases - merged with Client-facing advice (see above) |
| (new) | C11 | added | yes (most frequent) | AI strategy, spending, data readiness, talent, rankings - most 'hype' text. Not a use; kept so the index can separate talk from use |
| (new) | C12 | added | yes (most frequent in 10-K) | AI risk factors, AI regulation, board oversight - dominant in 10-K Item 1A and proxies |
| (new) | C00 | added | yes | Keyword hits not about the firm's AI (macro, policy, metaphors, glossary, AI companies as clients) - needed to measure false positives |

## 9. Not yet supported by evidence

- **Portfolio construction/optimization** (asset allocation, factor models, rebalancing): No passage describes AI in allocation or rebalancing. AWM AI text is about research and advisor tools (C10, C05). Re-test when asset managers / retirement firms are added
- **Compliance & regulatory** (surveillance, regulatory reporting automation): No passage on AI for surveillance or regulatory reporting. Sanctions/transaction screening went to C01; regulation OF AI went to C12. Re-test with other banks
- **Insurance underwriting**: starter 'Underwriting' example; banks only lend, so C02 covers lending only. Add a sub-tag if insurers join.
- **Customer chatbots**: starter 'Customer service' example; no JPM passage names one (BAC's Erica is expected).
- **AI for cyber-defence**: not in the starter list and not in the sample; C01 excludes it for now.

These stay out of the taxonomy until passages from other firms or sectors support them. The retirement-plan sub-tags described in Part 1.5 (participant advice, retirement income modelling, plan design and auto-features, sponsor analytics, participant chatbots) are also not covered yet: they need filings from retirement-plan providers.

## 10. Change log and open decisions

| ID | Categories | Change | Reason | Status |
|---|---|---|---|---|
| CHG01 | all | Category = what the passage is about; how real it is moves to a separate 'framing' field (talk \| plan \| use, data/framing_rules.csv). New column allowed_framing per category. | TP3 label format has category and framing as separate fields; keeping status out of the categories avoids two ways of coding the same thing. | confirmed in v1.0 (2026-11-27) |
| CHG02 | C00 | Renamed 'Context only' to 'Not the firm's AI (incl. false positives)'; definition now names keyword false positives explicitly. Rules unchanged. | TP3 label format defines C00 as the false-positive code; the index drops these passages. | confirmed in v1.0 (2026-11-27) |
| CHG03 | C12; C03 | C12 is always framing = talk. Risk factors saying the firm's own AI models may fail go to C12 (talk), not C03 (use). C03 keeps descriptive text such as the MD&A model-risk section. | 10-K risk factors repeat every year and are legal boilerplate; counting them as deployment would inflate the index - the client's main concern. | confirmed in v1.0 (2026-11-27) |
| CHG04 | C11 | C11 allows talk, plan or use: firm-wide claims ('400 use cases in production', 'we use AI across the firm') are use with low specificity; budgets and hires are plan; ambition alone is talk. | Keeps firm-wide adoption claims in the index without forcing them into a business-function category. | confirmed in v1.0 (2026-11-27) |
| CHG05 | all | Re-source examples from 10-Ks. Only 3 of the 39 examples come from a 10-K (32 from annual-report letters, 3 from proxies, 1 from an 8-K). Examples that were gold-set passages (C03 [1], C12 [1]-[2], use [1]) were removed so the agent is not shown its own test items. | TP3 scope is 10-K only, so examples must come from the documents the agent will read. | done for C00, C11, C12, talk and use (2026-11-27); C01-C10 and plan keep annual-report examples - no AI-use 10-K passage outside the gold set |
| CHG06 | C02 | Broaden C02 to 'Underwriting & decisioning (credit and insurance)'. | MetLife, Voya and Principal are now in scope; insurance underwriting was a starter category with no bank evidence. | rejected for v1.0 - no 10-K evidence of AI use in the 187 TP3 passages |
| CHG07 | new C13? | Possible new category: portfolio construction / investment management (asset allocation, rebalancing, factor models). | BlackRock and T. Rowe Price are now in scope; JPM text had no evidence for it. | rejected for v1.0 - no 10-K evidence of AI use in the 187 TP3 passages |
| CHG08 | C05; C06 | Retirement sub-tags (participant advice, retirement income modelling, plan design and auto-features, participant chatbots) as sub-tags of C05/C06, not new categories. | Client priority (retirement chapter); Part 1.5 says to layer them on the general categories. | rejected for v1.0 - no 10-K evidence of AI use in the 187 TP3 passages |
| CHG09 | C05 | Split C05 into advice vs. marketing if coders keep separating them. | Open since v0.1; Schwab (robo-advice) may make the split necessary. | rejected for v1.0 - no 10-K evidence of AI use in the 187 TP3 passages |
| CHG10 | C12; C00 (specificity) | Specificity rules for risk text: 1 when AI is one item in a list or a generic keep-pace risk; 2 when only the risk domain is named (cyber, model risk, governance, attacker AI); 3 only when a function is tied to the AI itself. | 16 of 17 specificity disagreements in the gold set were C12 passages one point apart. | applied (rules from gold-set adjudication) |
| CHG11 | C12; C01-C10 (framing) | The own-model-failure rule applies only when AI use sits inside the risk clause; a separate sentence stating own AI use for a named function is coded as that function, use (G042 -> C10). | Gold-set adjudication of G042 vs G060. | applied (rules from gold-set adjudication) |
| CHG12 | C11 (framing) | For C11, use = the capability activity is in place (training delivered, academy available, investment made and integrated). | Gold-set adjudication of G002, G005, G034. | applied (rules from gold-set adjudication) |
| CHG13 | C00; C12 | AI named only as an industry or competitive trend in a list, with no stated effect on the firm, is C00; an explicit competitive risk stays C12. | Gold-set adjudication of G046. | applied (rules from gold-set adjudication) |

## 11. Limitations

- **One firm.** Every example comes from JPM, so the taxonomy describes how one bank talks about AI. Category boundaries may move when other banks are added.
- **Where the text comes from.** Most concrete uses appear in annual-report shareholder letters, which are promotional and unaudited; the categories record what firms *say*, not verified deployment.
- **Scope change.** The final index reads 10-K filings only. Examples for C00, C11, C12 and talk now come from 10-Ks of the eight TP3 firms; the AI-use categories (C01-C10) and plan keep annual-report examples because the 10-Ks have almost no AI-use passages outside the gold set, which examples must not reuse.
- **Keyword recall.** Uses described without any AI term are not found, so some uses may be missing.
- **One category per passage.** Passages that name several uses are coded by their main use; the others are lost at this level.
- **Drafted with AI assistance.** The team must check every definition, rule and paraphrase against the cited passages before submission.

## 12. Citation and paraphrase policy

Examples are paraphrased, never copied, and each cites the firm, document, filing date, SEC accession number, page or section, and the passage id. The full passage text is in `outputs/part2/ai_passages.csv` (10-K) and `outputs/part2/archive/draft_jpm_all_forms/ai_passages.csv` (drafting pool) for checking; it is a working file and is not reproduced here (see the appendix).

## Appendix: Source passages (`outputs/part2/ai_passages.csv`)

This file holds every passage in the TP3 10-K filings that mentions AI, one passage per row. `src/part2_extract_ai_passages.py` scans each filing for the AI terms in `data/ai_keywords.csv` (e.g. AI, artificial intelligence, machine learning, generative AI), cuts out the matching sentence with one sentence either side, and merges matches that sit close together. The taxonomy was first drafted from `outputs/part2/archive/draft_jpm_all_forms/ai_passages.csv`, the same columns for all JPM forms: 165 passages (147 unique). The 10-K file holds 187 passages (120 unique) from BAC, BLK, JPM, MET, PFG, SCHW, TROW, VOYA.

| Column | Meaning |
|---|---|
| `passage_id` | Unique id; the examples in section 5 cite it — search for it to find the original text |
| `firm_id`, `quarter`, `form` | Firm, period and document type the passage comes from |
| `section`, `page` | Where in the document it sits (e.g. Item 1A Risk Factors; PDF page for annual reports) |
| `text` | The passage itself (verbatim) |
| `matched_terms` | The AI terms found in it |
| `dup_of` | Filled when the passage repeats an earlier one (e.g. the annual report reprinting the 10-K); such rows are read once |

Other columns (accession number, filing date, character positions) trace each passage back to the exact filing on SEC EDGAR.

The `text` column is copied verbatim from the filings. It is kept as an internal working file for checking and coding only; any text used in a report is paraphrased and cited, as in section 5.
