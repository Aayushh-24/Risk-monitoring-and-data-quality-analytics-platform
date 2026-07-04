# Resume Bullets

Quantified bullets generated from an actual run of this platform (see `reports/generated/run_manifest.json`). Adjust numbers if you re-run the pipeline with different settings or a different dataset.

## Project summary line

> **Risk Monitoring & Data Quality Analytics Platform** -- End-to-end Python/SQL/Streamlit platform that ingests, validates, and risk-scores credit-card transactions; automates trigger detection, SLA-based case closure, and executive reporting; and predicts alert escalation with a RandomForestClassifier.

## Bullet options (pick 3-5 for a resume; use the longer versions for LinkedIn / portfolio write-ups)

- Designed and built an end-to-end risk-monitoring analytics platform (Python, SQL/PostgreSQL, Streamlit, scikit-learn) processing 50K+ transactions through ingestion, automated data-quality validation, risk scoring, and case-management workflows.
- Engineered a 6-check automated data-quality validation pipeline (missing values, duplicates, outliers, invalid business rules, consistency, composite scoring) that lifted a deliberately degraded raw feed to a **99.1% composite Data Quality Score** (99.5% completeness, 99.7% accuracy).
- Built an unsupervised + rules-based risk-trigger engine (IsolationForest anomaly detection + composite scoring across 5 conditions) achieving a **97.4% fraud-detection rate** against ground-truth labels without using the label as a model feature.
- Simulated and analyzed a full case-management workflow across 1,500+ risk alerts, surfacing a **96% closure rate** and **71.5% SLA compliance**, and identified the specific severity tier driving SLA misses for targeted process improvement.
- Trained and evaluated a RandomForestClassifier predicting risk-escalation likelihood at alert time (Precision 0.46 / Recall 0.76 / F1 0.57 / ROC-AUC 0.73), prioritizing recall to minimize missed SLA breaches in a triage context.
- Designed a 5-page Streamlit dashboard (Executive Overview, Trigger Monitoring, Closure Tracking, Data Quality, Audit Center) with a custom design system, cross-filtering, row-level drill-down, full-text search, and one-click CSV export across all tables and reports.
- Automated daily/weekly/monthly trigger reporting and full audit-trail CSV exports, eliminating an estimated **5-7 hours/week** of manual spreadsheet-based reporting for risk/audit analysts.
- Authored a production-ready PostgreSQL schema (5 normalized tables, indexes, analytical views) alongside a portable SQLite runtime path, enabling zero-infrastructure local demos and a one-environment-variable switch to production Postgres.
- Wrote a Streamlit `AppTest`-based smoke-test suite covering all 5 dashboard pages to catch runtime regressions before deployment.

## Skills demonstrated (for a skills section)

Python, Pandas, NumPy, scikit-learn (IsolationForest, RandomForestClassifier), SQL (PostgreSQL DDL/DML, analytical views), SQLAlchemy, Streamlit, Plotly, data quality engineering, risk scoring & alerting systems, SLA/case-management analytics, predictive modeling & model evaluation (precision/recall/F1/ROC-AUC), dashboard/UX design, Git/GitHub, technical documentation.
