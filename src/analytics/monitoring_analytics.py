"""
monitoring_analytics.py  (Phase 4 -- Monitoring Analytics)
---------------------------------------------------------------
Answers the four business questions the platform is built to support, and
produces the KPI set used on the Executive Overview dashboard page plus the
`daily_summary` rollup table.

Business questions answered here:
  1. Which entities trigger the highest risk?      -> entity_risk_ranking()
  2. What patterns appear before incidents?         -> pre_incident_patterns()
  3. How does closure performance change?           -> closure_performance_trend()
  4. What causes repeated alerts?                    -> repeat_alert_analysis()
"""
from __future__ import annotations

import pandas as pd

from src import config


# ---------------------------------------------------------------------------
# Q1: Which entities trigger the highest risk?
# ---------------------------------------------------------------------------
def entity_risk_ranking(events_df: pd.DataFrame, top_n: int | None = None) -> pd.DataFrame:
    if events_df.empty:
        return pd.DataFrame()
    g = events_df.groupby("entity_id").agg(
        total_alerts=("risk_event_id", "count"),
        critical_alerts=("severity", lambda s: (s == "Critical").sum()),
        high_alerts=("severity", lambda s: (s == "High").sum()),
        avg_risk_score=("risk_score", "mean"),
        max_risk_score=("risk_score", "max"),
        distinct_trigger_types=("trigger_type", "nunique"),
        last_alert_at=("triggered_at", "max"),
    ).reset_index()
    g["avg_risk_score"] = g["avg_risk_score"].round(2)
    g = g.sort_values(["total_alerts", "avg_risk_score"], ascending=False)
    return g.head(top_n) if top_n else g


# ---------------------------------------------------------------------------
# Q2: What patterns appear before incidents?
# ---------------------------------------------------------------------------
def pre_incident_patterns(events_df: pd.DataFrame, transactions_df: pd.DataFrame) -> pd.DataFrame:
    if events_df.empty:
        return pd.DataFrame()
    incidents = events_df[events_df["severity"].isin(["Critical", "High"])].copy()
    if incidents.empty:
        return pd.DataFrame()

    tx = transactions_df.copy()
    tx["txn_timestamp"] = pd.to_datetime(tx["txn_timestamp"])
    incidents["triggered_at"] = pd.to_datetime(incidents["triggered_at"])

    rows = []
    for _, ev in incidents.iterrows():
        window_start = ev["triggered_at"] - pd.Timedelta(hours=24)
        prior = tx[
            (tx["entity_id"] == ev["entity_id"])
            & (tx["txn_timestamp"] >= window_start)
            & (tx["txn_timestamp"] <= ev["triggered_at"])
        ]
        rows.append({
            "risk_event_id": ev["risk_event_id"],
            "entity_id": ev["entity_id"],
            "severity": ev["severity"],
            "trigger_type": ev["trigger_type"],
            "txn_count_24h_before": len(prior),
            "avg_amount_24h_before": round(prior["amount"].mean(), 2) if len(prior) else 0,
            "max_amount_24h_before": round(prior["amount"].max(), 2) if len(prior) else 0,
        })
    pattern_df = pd.DataFrame(rows)

    baseline_count = transactions_df.groupby("entity_id").size().mean()
    baseline_amount = transactions_df["amount"].mean()
    pattern_df.attrs["baseline_txn_count"] = round(baseline_count, 2)
    pattern_df.attrs["baseline_amount"] = round(baseline_amount, 2)
    return pattern_df


# ---------------------------------------------------------------------------
# Q3: How does closure performance change over time?
# ---------------------------------------------------------------------------
def closure_performance_trend(closure_df: pd.DataFrame, freq: str = "W") -> pd.DataFrame:
    if closure_df.empty:
        return pd.DataFrame()
    df = closure_df.copy()
    df["opened_at"] = pd.to_datetime(df["opened_at"])
    df["period"] = df["opened_at"].dt.to_period(freq).dt.start_time

    g = df.groupby("period").apply(
        lambda d: pd.Series({
            "cases_opened": len(d),
            "cases_closed": (d["status"] == "Closed").sum(),
            "closure_rate_pct": round(100 * (d["status"] == "Closed").mean(), 2),
            "avg_resolution_time_hrs": round(d["resolution_time_hrs"].dropna().mean(), 2) if d["resolution_time_hrs"].notna().any() else None,
            "sla_compliance_pct": round(100 * (~d["sla_breached"]).mean(), 2),
        }),
        include_groups=False,
    ).reset_index()
    return g


# ---------------------------------------------------------------------------
# Q4: What causes repeated alerts?
# ---------------------------------------------------------------------------
def repeat_alert_analysis(events_df: pd.DataFrame, closure_df: pd.DataFrame | None = None) -> pd.DataFrame:
    if events_df.empty:
        return pd.DataFrame()
    g = (
        events_df.groupby(["entity_id", "trigger_type"])
        .agg(alert_count=("risk_event_id", "count"),
             avg_risk_score=("risk_score", "mean"),
             first_seen=("triggered_at", "min"),
             last_seen=("triggered_at", "max"))
        .reset_index()
    )
    g = g[g["alert_count"] > 1].sort_values("alert_count", ascending=False)
    g["avg_risk_score"] = g["avg_risk_score"].round(2)

    if closure_df is not None and not closure_df.empty:
        repeat_ids = events_df.merge(g[["entity_id", "trigger_type"]], on=["entity_id", "trigger_type"])["risk_event_id"]
        repeat_closures = closure_df[closure_df["risk_event_id"].isin(repeat_ids)]
        g.attrs["repeat_breach_rate_pct"] = round(100 * repeat_closures["sla_breached"].mean(), 2) if len(repeat_closures) else 0
    return g


# ---------------------------------------------------------------------------
# KPI summary (Executive Overview page)
# ---------------------------------------------------------------------------
def compute_kpis(events_df: pd.DataFrame, closure_df: pd.DataFrame, transactions_df: pd.DataFrame,
                  validation_logs: pd.DataFrame | None = None) -> dict:
    kpis = {
        "total_transactions": len(transactions_df),
        "total_amount": round(transactions_df["amount"].sum(), 2) if len(transactions_df) else 0,
        "total_alerts": len(events_df),
        "critical_alerts": int((events_df["severity"] == "Critical").sum()) if not events_df.empty else 0,
        "open_triggers": int((closure_df["status"] != "Closed").sum()) if not closure_df.empty else 0,
        "closed_triggers": int((closure_df["status"] == "Closed").sum()) if not closure_df.empty else 0,
        "closure_rate_pct": round(100 * (closure_df["status"] == "Closed").mean(), 2) if not closure_df.empty else 0,
        "avg_resolution_time_hrs": round(closure_df["resolution_time_hrs"].dropna().mean(), 2) if not closure_df.empty and closure_df["resolution_time_hrs"].notna().any() else 0,
        "avg_risk_score": round(events_df["risk_score"].mean(), 2) if not events_df.empty else 0,
        "sla_compliance_pct": round(100 * (~closure_df["sla_breached"]).mean(), 2) if not closure_df.empty else 0,
    }
    if not transactions_df.empty:
        fraud_mask = transactions_df["is_fraud_label"].astype(bool)
        fraud_rows = transactions_df[fraud_mask]
        detected = fraud_rows.merge(events_df[["transaction_id"]].drop_duplicates(), on="transaction_id") if not events_df.empty else pd.DataFrame()
        kpis["fraud_detection_rate_pct"] = round(100 * len(detected) / len(fraud_rows), 2) if len(fraud_rows) else 0
    else:
        kpis["fraud_detection_rate_pct"] = 0
    if validation_logs is not None and not validation_logs.empty:
        kpis["data_quality_score"] = round(validation_logs.drop_duplicates("run_date")["data_quality_score"].mean(), 2)
    else:
        kpis["data_quality_score"] = 100.0
    return kpis


def build_daily_summary(transactions_df: pd.DataFrame, events_df: pd.DataFrame,
                         closure_df: pd.DataFrame, validation_logs: pd.DataFrame) -> pd.DataFrame:
    """Phase 4 deliverable: one row per calendar day feeding the dashboard & reports."""
    tx = transactions_df.copy()
    tx["day"] = pd.to_datetime(tx["txn_timestamp"]).dt.date
    daily_tx = tx.groupby("day").agg(total_transactions=("transaction_id", "count"),
                                      total_amount=("amount", "sum")).reset_index()

    if not events_df.empty:
        ev = events_df.copy()
        ev["day"] = pd.to_datetime(ev["triggered_at"]).dt.date
        daily_alerts = ev.groupby("day").agg(
            total_alerts=("risk_event_id", "count"),
            critical_alerts=("severity", lambda s: (s == "Critical").sum()),
            avg_risk_score=("risk_score", "mean"),
        ).reset_index()
    else:
        daily_alerts = pd.DataFrame(columns=["day", "total_alerts", "critical_alerts", "avg_risk_score"])

    if not closure_df.empty and not events_df.empty:
        merged = closure_df.merge(events_df[["risk_event_id", "triggered_at"]], on="risk_event_id")
        merged["day"] = pd.to_datetime(merged["triggered_at"]).dt.date
        daily_closure = merged.groupby("day").agg(
            open_triggers=("status", lambda s: (s != "Closed").sum()),
            closed_triggers=("status", lambda s: (s == "Closed").sum()),
            avg_resolution_time_hrs=("resolution_time_hrs", "mean"),
            sla_compliance_pct=("sla_breached", lambda s: 100 * (~s).mean()),
        ).reset_index()
        daily_closure["closure_rate_pct"] = round(
            100 * daily_closure["closed_triggers"] / (daily_closure["open_triggers"] + daily_closure["closed_triggers"]), 2
        )
    else:
        daily_closure = pd.DataFrame(columns=["day", "open_triggers", "closed_triggers", "avg_resolution_time_hrs", "sla_compliance_pct", "closure_rate_pct"])

    if not validation_logs.empty:
        daily_dq = validation_logs.drop_duplicates("run_date")[["run_date", "data_quality_score"]].rename(columns={"run_date": "day"})
    else:
        daily_dq = pd.DataFrame(columns=["day", "data_quality_score"])

    summary = daily_tx.merge(daily_alerts, on="day", how="left") \
                       .merge(daily_closure, on="day", how="left") \
                       .merge(daily_dq, on="day", how="left")
    summary = summary.fillna(0)
    summary = summary.rename(columns={"day": "summary_date"})

    fraud_by_day = tx.groupby("day")["is_fraud_label"].sum().reset_index().rename(columns={"day": "summary_date", "is_fraud_label": "actual_fraud_count"})
    summary = summary.merge(fraud_by_day, on="summary_date", how="left")
    summary["fraud_detection_rate_pct"] = summary["critical_alerts"].where(summary["actual_fraud_count"] > 0, 0)
    summary = summary.drop(columns=["actual_fraud_count"])

    return summary.sort_values("summary_date").reset_index(drop=True)
