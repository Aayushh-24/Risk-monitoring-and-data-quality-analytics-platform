"""
app.py -- Executive Overview (Page 1)
----------------------------------------
Entry point for the Risk Monitoring & Data Quality Analytics Platform.
Run with:  streamlit run dashboard/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from charts import donut, gauge, style_fig, trend_line  # noqa: E402
import plotly.graph_objects as go  # noqa: E402
from common import (  # noqa: E402
    alert_indicator, ensure_data_ready, inject_global_css, kpi_row, load_closure_tracking,
    load_daily_summary, load_risk_events, load_transactions, load_validation_logs, page_header,
    section_title, sidebar_brand, sidebar_footer_meta, sidebar_global_filters,
)

from src.analytics import monitoring_analytics as ma  # noqa: E402

st.set_page_config(
    page_title="Executive Overview | Risk Monitoring Platform",
    page_icon="📡",
    layout="wide",
    initial_sidebar_state="expanded",
)
inject_global_css()
ensure_data_ready()

sidebar_brand()

transactions = load_transactions()
events = load_risk_events()
closure = load_closure_tracking()
validation_logs = load_validation_logs()
daily_summary = load_daily_summary()

min_date = transactions["txn_timestamp"].min().date()
max_date = transactions["txn_timestamp"].max().date()
start, end, severities, _ = sidebar_global_filters(min_date, max_date)
sidebar_footer_meta()

# ---------------------------------------------------------------------------
# Apply filters
# ---------------------------------------------------------------------------
mask_tx = (transactions["txn_timestamp"].dt.date >= start) & (transactions["txn_timestamp"].dt.date <= end)
tx_f = transactions[mask_tx]

if not events.empty:
    mask_ev = (events["triggered_at"].dt.date >= start) & (events["triggered_at"].dt.date <= end)
    if severities:
        mask_ev &= events["severity"].isin(severities)
    ev_f = events[mask_ev]
else:
    ev_f = events

if not closure.empty and not ev_f.empty:
    cl_f = closure[closure["risk_event_id"].isin(ev_f["risk_event_id"])]
else:
    cl_f = closure.iloc[0:0]

ds_f = daily_summary[(daily_summary["summary_date"].dt.date >= start) & (daily_summary["summary_date"].dt.date <= end)] if not daily_summary.empty else daily_summary

# ---------------------------------------------------------------------------
# Header + live alert strip
# ---------------------------------------------------------------------------
page_header(
    "Executive Overview",
    "Real-time operational risk posture across transactions, alerts, closure performance and data integrity.",
    eyebrow="RISK CONTROL CENTER",
)

critical_count = int((ev_f["severity"] == "Critical").sum()) if not ev_f.empty else 0
open_count = int((cl_f["status"] != "Closed").sum()) if not cl_f.empty else 0
col_a, col_b = st.columns([1, 1])
with col_a:
    alert_indicator(critical_count, "critical alerts in selected period", color="critical")
with col_b:
    alert_indicator(open_count, "cases still open / unresolved", color="high")

# ---------------------------------------------------------------------------
# KPI row
# ---------------------------------------------------------------------------
kpis = ma.compute_kpis(ev_f, cl_f, tx_f, validation_logs)

kpi_row([
    {"label": "Total Transactions", "value": f"{kpis['total_transactions']:,}", "color": "steel"},
    {"label": "Total Alerts", "value": f"{kpis['total_alerts']:,}", "color": "violet"},
    {"label": "Critical Alerts", "value": f"{kpis['critical_alerts']:,}", "color": "critical"},
    {"label": "Avg Risk Score", "value": f"{kpis['avg_risk_score']:.1f}", "color": "high"},
])
kpi_row([
    {"label": "Open Triggers", "value": f"{kpis['open_triggers']:,}", "color": "steel"},
    {"label": "Closed Triggers", "value": f"{kpis['closed_triggers']:,}", "color": "low"},
    {"label": "Closure Rate", "value": f"{kpis['closure_rate_pct']:.1f}%", "color": "low"},
    {"label": "Avg Resolution Time", "value": f"{kpis['avg_resolution_time_hrs']:.1f} hrs", "color": "violet"},
])

st.write("")

# ---------------------------------------------------------------------------
# Trend charts
# ---------------------------------------------------------------------------
left, right = st.columns([1.4, 1])
with left:
    section_title("Alert Volume Trend", "Daily risk events by severity, selected period")
    if not ev_f.empty:
        daily_sev = (
            ev_f.assign(day=ev_f["triggered_at"].dt.date)
            .groupby(["day", "severity"]).size().reset_index(name="alerts")
        )
        pivot = daily_sev.pivot(index="day", columns="severity", values="alerts").fillna(0).reset_index()
        present_sevs = [s for s in ["Critical", "High", "Medium", "Low"] if s in pivot.columns]
        fig = go.Figure()
        sev_colors = {"Critical": "#D7263D", "High": "#F2A007", "Medium": "#3A6EA5", "Low": "#1B998B"}
        for s in present_sevs:
            fig.add_trace(go.Bar(x=pivot["day"], y=pivot[s], name=s, marker_color=sev_colors[s]))
        fig.update_layout(barmode="stack")
        st.plotly_chart(style_fig(fig, height=340), use_container_width=True)
    else:
        st.info("No alerts in the selected period.")

with right:
    section_title("Risk Score Distribution", "Composite score, 0-100")
    if not ev_f.empty:
        fig = donut(
            ev_f["severity"].value_counts().rename_axis("severity").reset_index(name="count"),
            names="severity", values="count",
            color_map={"Critical": "#D7263D", "High": "#F2A007", "Medium": "#3A6EA5", "Low": "#1B998B"},
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No alerts in the selected period.")

left2, right2 = st.columns([1.4, 1])
with left2:
    section_title("Transaction Volume & Value", "Daily transaction count and total amount processed")
    daily_tx = tx_f.assign(day=tx_f["txn_timestamp"].dt.date).groupby("day").agg(
        transactions=("transaction_id", "count"), amount=("amount", "sum")
    ).reset_index()
    if not daily_tx.empty:
        fig = go.Figure()
        fig.add_trace(go.Bar(x=daily_tx["day"], y=daily_tx["transactions"], name="Transactions", marker_color="#BFD3E8", yaxis="y1"))
        fig.add_trace(go.Scatter(x=daily_tx["day"], y=daily_tx["amount"], name="Total Amount ($)", line=dict(color="#3A6EA5", width=2.5), yaxis="y2"))
        fig.update_layout(
            yaxis=dict(title="Transactions"),
            yaxis2=dict(title="Amount ($)", overlaying="y", side="right", showgrid=False),
        )
        st.plotly_chart(style_fig(fig, height=340), use_container_width=True)
    else:
        st.info("No transactions in the selected period.")

with right2:
    section_title("SLA Compliance", "Cases resolved within target window")
    sla_val = kpis["sla_compliance_pct"]
    st.plotly_chart(gauge(sla_val, "SLA Compliance", target=85), use_container_width=True)
    st.plotly_chart(gauge(kpis["data_quality_score"], "Data Quality Score", target=95), use_container_width=True)

st.caption(
    "Risk Monitoring & Data Quality Analytics Platform -- built on a synthetic recreation of the "
    "Credit Card Fraud Detection dataset schema (Time / V1-V28 / Amount / Class). "
    "Use the sidebar to navigate to Trigger Monitoring, Closure Tracking, Data Quality and the Audit Center."
)
