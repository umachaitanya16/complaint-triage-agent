# QuickKart Customer Complaint Triage & Escalation Agent

An end-to-end Business Analytics and Agentic AI pipeline for **QuickKart** (a fictional Indian e-commerce platform) that quantifies support backlog risk, enforces company refund/escalation policies via structured LLM outputs, and routes customer tickets between zero-touch automation and human-in-the-loop review.

---

## Business Problem & Baseline Impact
Manual ticket triage across high-volume support channels creates SLA breaches, inconsistent policy enforcement, and delayed escalation of legal/fraud risks.

* **Dataset Audited:** 8,474 historical customer support tickets stored in SQLite (`data/support_db.sqlite`)
* **Revenue at Risk:** ₹37.04M across open and delayed orders
* **Core Objective:** Separate safe, policy-compliant auto-resolutions from high-value (`> ₹2,000`), severely delayed, and P0 Legal/Fraud escalations while preserving full auditability.

---

## System Architecture (As-Is to To-Be Workflow)
![QuickKart Support Triage Workflow](workflow.png)

1. **Data Cleaning & Ingestion (`src/01_clean_kaggle_data.py`):** Standardizes ticket fields, delivery timelines, and INR order values into `data/cleaned_tickets.csv` and `data/support_db.sqlite` (`support_tickets` table).
2. **Baseline KPI Analysis (`src/02_kpi_analysis.sql`, `src/02_run_kpis.py`):** Calculates ticket volume, open backlog by channel, VIP exposure, and a deterministic 6-bucket SQL benchmark.
3. **Executive BI Dashboard (`Dashboards/support_kpi_dashboard.pbix`):** Interactive Power BI dashboard with slicers for `customer_tier`, `ticket_channel`, and `delivery_status`.
4. **Policy-Grounded AI Triage Agent (`src/03_triage_agent.py`):** Uses the Google Gemini API (`google-genai` SDK) grounded in `data/company_policy.md` with strict **Pydantic** JSON schema enforcement and batched inference (10 tickets/request) to classify tickets, cite policy clauses, draft customer replies, and log audit trails to SQLite (`triage_results`) and CSV (`data/triage_results.csv`).

---

## Executive KPI Dashboard
![QuickKart Power BI KPI Dashboard](Dashboards/dashboard_preview.png)

---

## Policy Hierarchy & Validation Results
The triage agent enforces QuickKart's 6-tier decision hierarchy in strict priority order and was validated on a **20-ticket evaluation suite** combining **15 stratified SQLite tickets** and **5 custom Indian e-commerce edge cases** (including Hinglish UPI double-debit complaints, counterfeit/Consumer Court threats, VIP high-value damage claims, >30-day return requests, and missing Order IDs).

| Triage Bucket | Validation Count | Routing Mode |
| :--- | :---: | :--- |
| `1. Auto-Refund Eligible (<=₹2,000)` | 4 | Automated |
| `2. Tier-2 Manager Approval` | 4 | Human Escalation |
| `3. Critical P0 (Legal/Fraud)` | 3 | Human Escalation (Immediate) |
| `4. Out of Policy (>30 Days)` | 4 | Automated |
| `5. Missing Order ID` | 2 | Automated (Info Request) |
| `6. Standard Inquiry / Other` | 3 | Automated |
| **Total Evaluated** | **20** | **13 Automated (65%) / 7 Human Review (35%)** |

* **AI vs. Deterministic SQL Rule Agreement:** **20 / 20 (100.0%)**
* **Structured Output Reliability:** 100% schema-valid JSON via Pydantic (`TriageBatchResponse`), returning `triage_bucket`, `priority`, `recommended_action`, `requires_human_approval`, `confidence_score`, `policy_clause_cited`, `reasoning`, and `customer_reply_draft`.

---

## Repository Structure
```text
complaint-triage-agent/
├── Dashboards/
│   ├── dashboard_preview.png        # Exported Power BI dashboard snapshot
│   └── support_kpi_dashboard.pbix   # Power BI executive report
├── data/
│   ├── cleaned_tickets.csv          # Standardized support dataset
│   ├── company_policy.md            # Ground-truth QuickKart support & refund SOP
│   ├── support_db.sqlite            # SQLite DB (support_tickets + triage_results)
│   └── triage_results.csv           # Audit export of AI triage decisions & reply drafts
├── src/
│   ├── 01_clean_kaggle_data.py      # ETL & data standardization pipeline
│   ├── 02_kpi_analysis.sql          # Baseline KPI & bucket sizing queries
│   ├── 02_run_kpis.py               # Python runner for SQL KPI reconciliation
│   └── 03_triage_agent.py           # Batched Gemini + Pydantic AI triage agent
├── .gitignore                       # Excludes .env, .venv/, and raw data
├── requirements.txt                 # Python dependencies
├── workflow.png                     # As-Is / To-Be triage architecture diagram
└── README.md