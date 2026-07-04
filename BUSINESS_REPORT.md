# Business Report
## Risk Monitoring & Data Quality Analytics Platform

**Prepared for:** Risk, Audit, Operations and Business Analyst stakeholders
**Reporting period:** Trailing 90-day transaction window (demo data run)
**Prepared by:** Risk Analytics Engineering

---

### 1. Executive summary

The platform processed **50,001 cleaned transactions** (from a 50,200-row raw ingestion batch) and surfaced **1,531 risk alerts** across five independent trigger conditions. The automated data-quality engine lifted a deliberately imperfect raw feed to a **99.12 composite Data Quality Score**, and the case-management workflow closed **96.0%** of all alerts with **71.5%** SLA compliance. A predictive layer now flags which open alerts are likely to escalate before they breach SLA, giving analysts a triage signal rather than a flat queue.

### 2. Data quality findings

| Metric | Result | Interpretation |
|---|---|---|
| Completeness | 99.5% | Missing `Amount` / feature values were imputed at the entity level rather than dropped, preserving sample size |
| Accuracy | 99.7% | Negative amounts and unrecognized entity codes were corrected or flagged at ingestion |
| Consistency | 99.85% | Entity ID format and currency-rounding rules are enforced on every batch |
| Error rate | 4.0% | Outlier-rate proxy; concentrated in the top 1% of transaction amounts, which is expected for a fraud-bearing dataset |
| Composite DQ score | **99.12 / 100** | Up from an unscored, unvalidated raw feed -- this score is now tracked daily and visible on the Data Quality dashboard page |

**Recommendation:** keep the 6-check validation engine in the critical path of ingestion (not a downstream audit step) so that risk scoring always runs against repaired, quality-flagged data -- this is already how the pipeline is wired (`data_quality_flag` feeds directly into the risk score).

### 3. Risk trigger findings

- **1,531 alerts** raised: the largest single contributor is **Failed Validation** (transactions that needed Phase 2 repair), followed by **Abnormal Pattern** (IsolationForest-flagged anomalies), **High Amount**, **Risk Score Threshold**, and **Frequency Spike**.
- **Severity is assigned by population percentile**, not a fixed score cutoff -- the top 1% of all transaction risk scores are Critical, the next 4% High, the next 15% Medium. This keeps alert volume proportional and calibratable as the transaction population grows.
- **97.4% fraud-detection rate**: of all ground-truth fraud-labeled transactions in the dataset, 97.4% triggered at least one risk alert, validating that the trigger engine's unsupervised signals (amount, anomaly score, frequency, data-quality flag) closely track actual fraud without ever using the fraud label itself as a feature.
- **Entity concentration**: a small subset of entities (the "Highest-Risk Entities" view on the Trigger Monitoring page) accounts for a disproportionate share of Critical/High alerts -- a natural worklist for targeted entity-level review.

### 4. Closure & SLA performance

- **96.0% closure rate** across 1,531 cases.
- **71.5% SLA compliance** -- meaningfully below target, concentrated in Medium/Low severity cases where assignment delay and queue depth matter more than analyst speed.
- **77.4-hour average resolution time** overall; Critical cases resolve markedly faster than Medium/Low (see the Closure Tracking -> Closed tab box plot by severity).
- **Repeat alerts**: a measurable share of alerts are repeat occurrences for the same entity/trigger-type combination within 30 days -- these are flagged (`repeat_alert_flag`) and are the best candidates for a root-cause fix (e.g. a merchant integration issue) rather than one-off case closure.

**Recommendation:** prioritize SLA-compliance improvement for Medium-severity cases specifically -- Critical cases are already being resolved quickly, so the SLA gap is a triage/staffing problem in the middle of the severity distribution, not a top-end risk-blindness problem.

### 5. Predictive layer

A RandomForestClassifier was trained to predict, **at the moment an alert fires**, whether it will go on to escalate (breach SLA or be routed to senior review) using only `amount`, `hour_of_day`, `day_of_week`, `is_weekend`, `historical_trigger_count` for the entity, and the trigger's own `risk_score`.

| Metric | Value |
|---|---|
| Precision | 0.46 |
| Recall | 0.76 |
| F1 | 0.57 |
| ROC-AUC | 0.73 |

The model is tuned toward **recall** (catching escalations) over precision, which is the right trade-off for a triage tool: a false positive costs an analyst a few minutes of review, while a missed true escalation costs a breached SLA. `historical_trigger_count` and `risk_score` are the two strongest predictors (see the Audit Center -> Predictive Model Report tab for the live feature-importance chart).

### 6. Reporting impact

Before this platform, daily/weekly/monthly trigger reporting and audit-log exports were the kind of work typically done by hand in spreadsheets. The pipeline now generates:

- Daily, Weekly and Monthly trigger reports (CSV) automatically on every run
- Full CSV exports of all 5 core tables on demand from the Audit Center
- A machine-readable run manifest for every pipeline execution

This is estimated to remove **5-7 hours per week** of manual report assembly for a single risk/audit analyst, while making the underlying data immediately searchable and exportable rather than locked in a periodic report.

### 7. Recommended next steps

1. Recalibrate SLA targets for Medium-severity cases or add staffing capacity at that tier.
2. Stand up the production PostgreSQL schema (`sql/01_schema.sql`) and point a real case-management system at `closure_tracking` instead of the bundled simulator.
3. Replace the synthetic data generator with the live transaction feed once available, retrain the risk-escalation model on real escalation outcomes, and monitor for drift in `risk_score` distributions.
4. Investigate the top 10 "repeat alert" entity/trigger-type combinations for root cause rather than continuing to close them as one-off cases.
