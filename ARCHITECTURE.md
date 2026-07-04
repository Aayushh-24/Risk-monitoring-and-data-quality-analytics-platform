# Architecture

## System diagram

![Architecture Diagram](docs/assets/architecture.png)

## Mermaid version (renders natively on GitHub)

```mermaid
flowchart TB
    subgraph P1["Phase 1 -- Data Acquisition"]
        SRC["Credit Card Fraud dataset schema<br/>(Time / V1-V28 / Amount / Class)"] --> RAW["Raw layer<br/>data/raw/*.csv"]
        RAW --> SCHEMA["Schema Validator"] --> CLEAN["Clean layer<br/>data/clean/*.csv"]
    end

    subgraph P2["Phase 2 -- Data Quality Engine"]
        RAW --> DQ["Validation Engine<br/>(Missing / Duplicate / Outlier /<br/>Invalid Rules / Consistency)"] --> VLOG[("validation_logs")]
    end

    subgraph P3["Phase 3 -- Risk Trigger Engine"]
        CLEAN --> SCORE["Risk Scoring<br/>(IsolationForest + composite score)"] --> TRIG["5 Trigger Conditions"]
        TRIG --> EVENTS[("risk_events")]
        EVENTS --> RPT["Daily / Weekly / Monthly<br/>Trigger Reports"]
    end

    subgraph P4["Phase 4 -- Monitoring & Closure"]
        EVENTS --> CLOSE["Closure Simulator<br/>(Assignment / SLA / Status)"] --> CTRACK[("closure_tracking")]
        CLEAN --> AN["Monitoring Analytics<br/>(KPIs + 4 business questions)"]
        EVENTS --> AN
        CTRACK --> AN
        VLOG --> AN
        AN --> DSUM[("daily_summary")]
    end

    subgraph P6["Phase 6 -- Predictive Layer"]
        EVENTS --> ML["RandomForestClassifier<br/>(Risk Escalation Model)"]
        CTRACK --> ML
    end

    DB[("PostgreSQL / SQLite<br/>5 core tables")]
    CLEAN --> DB
    EVENTS --> DB
    CTRACK --> DB
    VLOG --> DB
    DSUM --> DB

    subgraph P5["Phase 5 -- Streamlit Dashboard"]
        DASH["Executive Overview | Trigger Monitoring |<br/>Closure Tracking | Data Quality | Audit Center"]
    end

    DB --> DASH
    ML --> DASH
    DASH --> USERS(["Risk / Audit / Ops /<br/>BA / Monitoring Teams"])
```

## Layer-by-layer notes

| Layer | Module(s) | Responsibility |
|---|---|---|
| Data Acquisition | `src/ingestion/` | Generates/loads the transaction stream, validates structural schema, builds the clean layer |
| Data Quality | `src/data_quality/` | 6 automated checks per ingestion batch -> `validation_logs` |
| Risk Engine | `src/risk_engine/` | Composite risk scoring (IsolationForest + rules), 5 trigger conditions -> `risk_events`, closure-workflow simulation -> `closure_tracking` |
| Analytics | `src/analytics/` | KPI computation, the 4 business questions, `daily_summary` rollup |
| Predictive Layer | `src/ml/` | RandomForestClassifier predicting risk escalation, metrics + feature importances |
| Reporting | `src/reporting/` | Daily/Weekly/Monthly trigger reports, audit CSV exports, run manifest |
| Persistence | `src/utils/db.py` + `sql/` | SQLAlchemy engine abstraction; ships against bundled SQLite by default, points at PostgreSQL via `DATABASE_URL` |
| Presentation | `dashboard/` | 5-page Streamlit application (Executive Overview, Trigger Monitoring, Closure Tracking, Data Quality, Audit Center) |
| Orchestration | `scripts/run_pipeline.py` | Single command that runs Phases 1-4 and 6 end-to-end and persists every table |

## Why SQLite by default, but PostgreSQL-ready

The platform is designed against PostgreSQL (`sql/01_schema.sql`, `sql/02_views.sql`, `sql/03_sample_queries.sql` are all Postgres DDL/DML). For a project that needs to be cloned and run immediately -- including on Streamlit Community Cloud, which does not provide a managed database -- every module talks to the database through `src/utils/db.py`, which defaults to a bundled SQLite file with an identical table shape. Setting the `DATABASE_URL` environment variable to a Postgres connection string (see `deployment/DEPLOYMENT_GUIDE.md`) repoints the entire pipeline at production Postgres with no code changes.
