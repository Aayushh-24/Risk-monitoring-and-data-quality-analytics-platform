# Risk Monitoring & Data Quality Analytics Platform

**An end-to-end operational-risk analytics platform** that ingests a credit-card transaction stream, validates data quality, raises automated risk-trigger alerts, tracks case closure against SLA, predicts which alerts will escalate, and reports all of it through a five-page Streamlit control center.

Built for **Risk, Audit, Operations, Business Analyst and Monitoring teams** who need one place to answer: *what's risky right now, is our data trustworthy, and are we closing cases fast enough?*

---

## 1. What this project does

| Phase | What it builds | Where |
|---|---|---|
| 1 -- Data Acquisition | Raw + clean transaction layers, schema validation | `src/ingestion/` |
| 2 -- Data Quality Validation | 6 automated checks -> `validation_logs`, composite DQ score | `src/data_quality/` |
| 3 -- Risk Trigger Engine | 5 trigger conditions -> `risk_events`, Daily/Weekly/Monthly reports | `src/risk_engine/` |
| 4 -- Monitoring Analytics | KPIs, closure tracking, the 4 core business questions | `src/analytics/`, `src/risk_engine/closure_simulator.py` |
| 5 -- Dashboard (Streamlit) | 5-page control center | `dashboard/` |
| 6 -- Predictive Layer | RandomForestClassifier predicting risk escalation | `src/ml/` |
| 7 -- Deployment | SQL scripts, architecture diagram, business report, deployment guide | `sql/`, `ARCHITECTURE.md`, `reports/`, `deployment/` |

## 2. Live results from the bundled demo run

These numbers come straight from `reports/generated/run_manifest.json` after running the pipeline once on 90 days of synthetic transaction data (50,001 clean transactions):

- **Data Quality Score: 99.12 / 100** -- 99.5% completeness, 99.7% accuracy, 99.85% consistency, 4.0% error rate, computed from raw data that had ~1.5% missing values, ~0.4% duplicates and ~0.3% invalid records deliberately injected and then automatically caught and repaired.
- **1,531 risk alerts** raised across 5 trigger types over 90 days, with a **97.4% fraud-detection rate** against the dataset's ground-truth fraud labels.
- **96.0% case closure rate**, 71.5% SLA compliance, 77.4-hour average resolution time across 1,531 simulated case-management workflows.
- **Risk-escalation model**: Precision 0.46 / Recall 0.76 / F1 0.57 / ROC-AUC 0.73 on a RandomForestClassifier predicting which open alerts will breach SLA or escalate.

Re-run `python scripts/run_pipeline.py` any time to regenerate these with fresh randomness, or point at a different time window via `src/config.py`.

## 3. Dashboard -- 5 pages, one design system

| Page | Highlights |
|---|---|
| **Executive Overview** | KPI cards (alerts, closure rate, SLA, avg risk score), severity donut, stacked alert-volume trend, transaction volume/value chart, SLA + Data Quality gauges |
| **Trigger Monitoring** | Searchable alerts feed with drill-down to the underlying transaction & 24h pre-incident pattern, trigger-type breakdown, entity risk ranking, Daily/Weekly/Monthly trigger reports |
| **Closure Tracking** | Analyst workload, pending queue with case age, closed-case resolution-time distributions, weekly closure/SLA trend, repeat-alert analysis |
| **Data Quality** | Completeness trend, error-rate trend vs. composite DQ score, failed-records-by-check breakdown, full validation-log table |
| **Audit Center** | Full-text search across all 5 tables, one-click CSV export of every table and report, predictive-model report (confusion matrix + feature importances), last-run manifest |

**Design system:** Ink-navy sidebar, off-white canvas, Inter for UI text and **IBM Plex Mono for every KPI number and data table** -- a deliberate "control-room ledger" signature that reads like a risk/audit terminal rather than a generic admin template. Severity and status are colour-coded consistently everywhere (Critical = red, High = amber, Medium = steel blue, Low = teal).

**Cross-cutting features:** sidebar date/severity/trigger/status/analyst filters on every page, free-text search, row-level drill-down, CSV export on every table and report, pulsing alert indicators for anything overdue or critical, and a one-click "Refresh pipeline" button that re-runs Phases 1-4 and 6 in place.

## 4. Tech stack

Python • Pandas • Scikit-learn (IsolationForest + RandomForestClassifier) • Streamlit • Plotly • SQL (PostgreSQL DDL, SQLite at runtime) • SQLAlchemy • GitHub

## 5. Data source

This platform is built against the schema and statistical profile of the well-known **Credit Card Fraud Detection** dataset (European cardholders, Sept. 2013, 284,807 transactions / 492 frauds, features `Time`, `V1`-`V28`, `Amount`, `Class` -- originally published by the ULB Machine Learning Group on Kaggle).

The environment this repository was assembled in has no outbound access to Kaggle, so `src/ingestion/data_loader.py` ships a **high-fidelity synthetic generator** that reproduces the exact same schema and the same statistical signature (heavy right-skewed `Amount`, ~0.3-0.5% fraud rate concentrated in a small "risky" entity subset, 28 anonymized PCA-style features). Every downstream module -- validation, scoring, triggers, ML -- is written against those column names and needs **zero code changes** to run on the real file.

**To use the real dataset:** download `creditcard.csv` from [kaggle.com/datasets/mlg-ulb/creditcardfraud](https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud), save it as `data/raw/creditcard_real.csv`, and set `USE_REAL_FILE = True` in `src/ingestion/data_loader.py` (or pass `source_csv=` to `generate_or_load_raw()`).

## 6. Quick start (runs immediately, no setup required)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. (Optional) pre-build the data + database -- the dashboard will also do this
#    automatically on first load if you skip this step.
python scripts/run_pipeline.py

# 3. Launch the dashboard
streamlit run dashboard/app.py
```

That's it -- the repo ships with a pre-populated `data/db/risk_platform.db` SQLite file, so `streamlit run dashboard/app.py` works the moment dependencies are installed. The sidebar's **"Refresh pipeline"** button re-runs everything end-to-end whenever you want fresh data.

### Running against PostgreSQL instead of SQLite

```bash
export DATABASE_URL="postgresql+psycopg2://user:password@host:5432/risk_platform"
psql "$DATABASE_URL" -f sql/01_schema.sql
psql "$DATABASE_URL" -f sql/02_views.sql
python scripts/run_pipeline.py
streamlit run dashboard/app.py
```

## 7. Folder structure

```
risk-monitoring-analytics-platform/
├── README.md
├── ARCHITECTURE.md
├── requirements.txt
├── .streamlit/config.toml          # theme + server config
├── data/
│   ├── raw/                        # Phase 1 raw layer
│   ├── clean/                       # Phase 1 clean layer
│   └── db/                          # bundled SQLite file (demo)
├── sql/
│   ├── 01_schema.sql                 # PostgreSQL DDL for the 5 core tables
│   ├── 02_views.sql                  # analytical views (entity ranking, closure trend, etc.)
│   └── 03_sample_queries.sql         # reference audit/analyst queries
├── src/
│   ├── config.py                     # single source of truth for paths & thresholds
│   ├── ingestion/                    # Phase 1: data_loader.py, schema_validator.py
│   ├── data_quality/                 # Phase 2: validation_engine.py
│   ├── risk_engine/                  # Phase 3/4: trigger_engine.py, closure_simulator.py
│   ├── analytics/                    # Phase 4: monitoring_analytics.py
│   ├── ml/                            # Phase 6: risk_escalation_model.py
│   ├── reporting/                    # Phase 3/7: report_generator.py
│   └── utils/db.py                   # SQLAlchemy engine (SQLite <-> PostgreSQL)
├── dashboard/
│   ├── app.py                         # Page 1: Executive Overview (entry point)
│   ├── common.py                     # theming, cached data loaders, shared UI components
│   ├── charts.py                     # Plotly chart theme + builders
│   ├── assets/styles.css             # design system
│   └── pages/
│       ├── 1_Trigger_Monitoring.py
│       ├── 2_Closure_Tracking.py
│       ├── 3_Data_Quality.py
│       └── 4_Audit_Center.py
├── scripts/run_pipeline.py           # single end-to-end orchestration entry point
├── tests/test_dashboard_pages.py     # Streamlit AppTest smoke tests for all 5 pages
├── reports/generated/                # daily/weekly/monthly reports + audit CSV exports (generated)
├── docs/assets/architecture.png      # rendered architecture diagram
├── BUSINESS_REPORT.md
├── RESUME_BULLETS.md
└── deployment/DEPLOYMENT_GUIDE.md
```

## 8. The 4 business questions this platform answers

Implemented in `src/analytics/monitoring_analytics.py` and surfaced on the **Trigger Monitoring** and **Closure Tracking** dashboard pages:

1. **Which entities trigger the highest risk?** -> `entity_risk_ranking()` -- ranks every entity by alert volume, critical-alert count and average composite risk score.
2. **What patterns appear before incidents?** -> `pre_incident_patterns()` -- compares the 24 hours of transaction activity preceding every Critical/High alert against baseline behaviour.
3. **How does closure performance change?** -> `closure_performance_trend()` -- weekly closure rate, SLA compliance and average resolution time.
4. **What causes repeated alerts?** -> `repeat_alert_analysis()` -- entity / trigger-type combinations with more than one alert inside a rolling 30-day window.

## 9. Testing

```bash
python -m pip install pytest   # if not already installed
python tests/test_dashboard_pages.py
```

Uses Streamlit's official `AppTest` framework to execute all 5 dashboard pages headlessly and assert zero uncaught exceptions -- a fast smoke test to run before every deploy.

## 10. Further reading

- [`ARCHITECTURE.md`](ARCHITECTURE.md) -- full system diagram and layer-by-layer design notes
- [`BUSINESS_REPORT.md`](BUSINESS_REPORT.md) -- stakeholder-facing summary of findings and recommendations
- [`RESUME_BULLETS.md`](RESUME_BULLETS.md) -- quantified bullets ready to drop into a resume/LinkedIn
- [`deployment/DEPLOYMENT_GUIDE.md`](deployment/DEPLOYMENT_GUIDE.md) -- Streamlit Community Cloud + GitHub deployment walkthrough
- [`sql/`](sql/) -- PostgreSQL schema, analytical views, and sample audit queries

## 11. License

MIT -- use this as a portfolio project, a take-home assignment starting point, or an internal proof-of-concept. Attribution appreciated but not required.
