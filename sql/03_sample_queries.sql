-- =============================================================================
-- 03_sample_queries.sql
-- Reference queries an Analyst / Audit team would run directly against
-- Postgres. These mirror exactly what src/analytics/monitoring_analytics.py
-- computes in pandas, so results can be cross-checked.
-- =============================================================================
SET search_path TO risk_platform;

-- Q1. Top 10 highest-risk entities this month
SELECT entity_id, total_alerts, critical_alerts, avg_risk_score
FROM v_entity_risk_ranking
LIMIT 10;

-- Q2. Daily trigger report for a given date
SELECT trigger_type, severity, COUNT(*) AS alerts
FROM risk_events
WHERE detection_date = CURRENT_DATE
GROUP BY trigger_type, severity
ORDER BY alerts DESC;

-- Q3. Weekly trigger report (last 8 weeks)
SELECT DATE_TRUNC('week', triggered_at)::DATE AS week_start,
       trigger_type,
       COUNT(*) AS alerts
FROM risk_events
WHERE triggered_at >= CURRENT_DATE - INTERVAL '56 days'
GROUP BY 1, 2
ORDER BY 1, 2;

-- Q4. Monthly trigger report (last 12 months)
SELECT DATE_TRUNC('month', triggered_at)::DATE AS month_start,
       COUNT(*) AS total_alerts,
       COUNT(*) FILTER (WHERE severity = 'Critical') AS critical_alerts
FROM risk_events
GROUP BY 1
ORDER BY 1;

-- Q5. Closure-rate trend by week
SELECT * FROM v_closure_performance ORDER BY week_start DESC LIMIT 12;

-- Q6. SLA compliance by severity band
SELECT re.severity,
       COUNT(*) AS total_cases,
       ROUND(100.0 * COUNT(*) FILTER (WHERE NOT ct.sla_breached) / NULLIF(COUNT(*),0), 2) AS sla_compliance_pct,
       ROUND(AVG(ct.resolution_time_hrs), 2) AS avg_resolution_hrs
FROM closure_tracking ct
JOIN risk_events re ON re.risk_event_id = ct.risk_event_id
GROUP BY re.severity
ORDER BY sla_compliance_pct ASC;

-- Q7. Repeat-alert entities (audit drill-down)
SELECT * FROM v_repeat_offenders LIMIT 20;

-- Q8. Open / pending case backlog by analyst
SELECT assigned_to,
       COUNT(*) FILTER (WHERE status = 'Open') AS open_cases,
       COUNT(*) FILTER (WHERE status = 'In Progress') AS in_progress,
       COUNT(*) FILTER (WHERE status = 'Pending Info') AS pending_info
FROM closure_tracking
WHERE status <> 'Closed'
GROUP BY assigned_to
ORDER BY open_cases DESC;

-- Q9. Data quality score trend (last 30 days)
SELECT * FROM v_daily_quality_trend
WHERE run_date >= CURRENT_DATE - INTERVAL '30 days'
ORDER BY run_date;

-- Q10. Fraud detection rate vs. labeled ground truth (model validation)
SELECT
    COUNT(*) FILTER (WHERE is_fraud_label) AS actual_fraud_count,
    COUNT(*) FILTER (WHERE is_fraud_label AND risk_score >= 70) AS detected_fraud_count,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE is_fraud_label AND risk_score >= 70)
        / NULLIF(COUNT(*) FILTER (WHERE is_fraud_label), 0), 2
    ) AS fraud_detection_rate_pct
FROM transactions;
