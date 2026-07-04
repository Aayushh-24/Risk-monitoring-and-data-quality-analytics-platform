-- =============================================================================
-- 02_views.sql
-- Analytical views used by the Monitoring Analytics layer (Phase 4) and by
-- the Streamlit dashboard for fast, pre-joined reads.
-- Target engine: PostgreSQL 14+
-- =============================================================================
SET search_path TO risk_platform;

-- -----------------------------------------------------------------------------
-- v_entity_risk_ranking
-- "Which entities trigger the highest risk?"
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_entity_risk_ranking AS
SELECT
    re.entity_id,
    COUNT(*)                                   AS total_alerts,
    COUNT(*) FILTER (WHERE re.severity = 'Critical')   AS critical_alerts,
    ROUND(AVG(re.risk_score), 2)               AS avg_risk_score,
    MAX(re.risk_score)                          AS max_risk_score,
    COUNT(DISTINCT re.trigger_type)             AS distinct_trigger_types,
    MAX(re.triggered_at)                        AS last_alert_at
FROM risk_events re
GROUP BY re.entity_id
ORDER BY total_alerts DESC, avg_risk_score DESC;

-- -----------------------------------------------------------------------------
-- v_closure_performance
-- "How does closure performance change over time?"
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_closure_performance AS
SELECT
    DATE_TRUNC('week', ct.opened_at)::DATE        AS week_start,
    COUNT(*)                                       AS cases_opened,
    COUNT(*) FILTER (WHERE ct.status = 'Closed')   AS cases_closed,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE ct.status = 'Closed') / NULLIF(COUNT(*), 0), 2
    )                                                AS closure_rate_pct,
    ROUND(AVG(ct.resolution_time_hrs), 2)           AS avg_resolution_time_hrs,
    ROUND(
        100.0 * COUNT(*) FILTER (WHERE NOT ct.sla_breached) / NULLIF(COUNT(*), 0), 2
    )                                                AS sla_compliance_pct
FROM closure_tracking ct
GROUP BY 1
ORDER BY 1;

-- -----------------------------------------------------------------------------
-- v_repeat_offenders
-- "What causes repeated alerts?" -- entities with >1 alert of the same
-- trigger_type within a 30-day window.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_repeat_offenders AS
SELECT
    entity_id,
    trigger_type,
    COUNT(*)            AS alert_count,
    MIN(triggered_at)   AS first_seen,
    MAX(triggered_at)   AS last_seen
FROM risk_events
GROUP BY entity_id, trigger_type
HAVING COUNT(*) > 1
ORDER BY alert_count DESC;

-- -----------------------------------------------------------------------------
-- v_pre_incident_patterns
-- "What patterns appear before incidents?" -- average transaction
-- characteristics in the 24h preceding a Critical/High alert vs. baseline.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_pre_incident_patterns AS
SELECT
    re.entity_id,
    re.risk_event_id,
    re.triggered_at,
    re.severity,
    t.amount                       AS triggering_amount,
    (
        SELECT ROUND(AVG(t2.amount), 2)
        FROM transactions t2
        WHERE t2.entity_id = re.entity_id
          AND t2.txn_timestamp BETWEEN re.triggered_at - INTERVAL '24 hours' AND re.triggered_at
    )                                AS avg_amount_24h_before,
    (
        SELECT COUNT(*)
        FROM transactions t3
        WHERE t3.entity_id = re.entity_id
          AND t3.txn_timestamp BETWEEN re.triggered_at - INTERVAL '24 hours' AND re.triggered_at
    )                                AS txn_count_24h_before
FROM risk_events re
JOIN transactions t ON t.transaction_id = re.transaction_id
WHERE re.severity IN ('Critical', 'High');

-- -----------------------------------------------------------------------------
-- v_daily_quality_trend
-- Rolling data-quality trend for the Data Quality dashboard page.
-- -----------------------------------------------------------------------------
CREATE OR REPLACE VIEW v_daily_quality_trend AS
SELECT
    run_date,
    ROUND(AVG(completeness_pct), 2) AS completeness_pct,
    ROUND(AVG(accuracy_pct), 2)     AS accuracy_pct,
    ROUND(AVG(consistency_pct), 2)  AS consistency_pct,
    ROUND(AVG(error_rate_pct), 2)   AS error_rate_pct,
    ROUND(AVG(data_quality_score), 2) AS data_quality_score
FROM validation_logs
GROUP BY run_date
ORDER BY run_date;
