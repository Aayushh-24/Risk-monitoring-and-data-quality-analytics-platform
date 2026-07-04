"""
2_Closure_Tracking.py -- Page 3
-----------------------------------
Case-management view over `closure_tracking`: assigned workload, pending
queue, closed-case performance, SLA compliance trend, and repeat-alert
("what causes repeated alerts?") analysis.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from charts import style_fig  # noqa: E402
from common import (  # noqa: E402
    alert_indicator, csv_download_button, empty_state, ensure_data_ready, inject_global_css,
    kpi_row, load_closure_tracking, load_risk_events, page_header, render_badge_table,
    section_title, severity_badge, sidebar_brand, sidebar_footer_meta, status_badge,
)

from src.analytics.monitoring_analytics import closure_performance_trend, repeat_alert_analysis  # noqa: E402

st.set_page_config(page_title="Closure Tracking | Risk Monitoring Platform", page_icon="🗂️", layout="wide")
inject_global_css()
ensure_data_ready()
sidebar_brand()

events = load_risk_events()
closure = load_closure_tracking()

if closure.empty:
    page_header("Closure Tracking", "Case-management workflow for every risk event.", eyebrow="PHASE 4 -- CASE MANAGEMENT")
    empty_state("No closure-tracking data found yet. Use the Refresh pipeline button in the sidebar.")
    st.stop()

merged = closure.merge(events[["risk_event_id", "entity_id", "trigger_type", "severity", "triggered_at"]], on="risk_event_id", how="left")

min_date = merged["opened_at"].min().date()
max_date = merged["opened_at"].max().date()
st.sidebar.markdown("### Filters")
date_range = st.sidebar.date_input("Date range", value=(min_date, max_date), min_value=min_date, max_value=max_date, key="rp_p3_date")
start, end = (date_range if isinstance(date_range, tuple) and len(date_range) == 2 else (min_date, max_date))
status_sel = st.sidebar.multiselect("Status", sorted(merged["status"].unique().tolist()),
                                     default=sorted(merged["status"].unique().tolist()), key="rp_p3_status")
analyst_sel = st.sidebar.multiselect("Assigned analyst", sorted(merged["assigned_to"].dropna().unique().tolist()),
                                      default=[], key="rp_p3_analyst")
sidebar_footer_meta()

mask = (merged["opened_at"].dt.date >= start) & (merged["opened_at"].dt.date <= end)
if status_sel:
    mask &= merged["status"].isin(status_sel)
if analyst_sel:
    mask &= merged["assigned_to"].isin(analyst_sel)
cl_f = merged[mask].copy()

page_header(
    "Closure Tracking",
    "Case-management workflow for every risk event -- assignment, SLA timers, resolution outcomes "
    "and repeat-alert patterns.",
    eyebrow="PHASE 4 -- CASE MANAGEMENT",
)

overdue = int(((cl_f["status"] != "Closed") & (cl_f["sla_due_at"] < pd.Timestamp.now())).sum())
alert_indicator(overdue, "cases past their SLA due date and still open", color="critical")

kpi_row([
    {"label": "Assigned (Total)", "value": f"{len(cl_f):,}", "color": "steel"},
    {"label": "Open / Pending", "value": f"{int((cl_f['status'] != 'Closed').sum()):,}", "color": "high"},
    {"label": "Closed", "value": f"{int((cl_f['status'] == 'Closed').sum()):,}", "color": "low"},
    {"label": "Closure Rate", "value": f"{100 * (cl_f['status'] == 'Closed').mean():.1f}%", "color": "low"},
])
kpi_row([
    {"label": "Avg Resolution Time", "value": f"{cl_f['resolution_time_hrs'].dropna().mean():.1f} hrs" if cl_f['resolution_time_hrs'].notna().any() else "n/a", "color": "violet"},
    {"label": "SLA Compliance", "value": f"{100 * (~cl_f['sla_breached']).mean():.1f}%", "color": "steel"},
    {"label": "Escalated Cases", "value": f"{int((cl_f['status'] == 'Escalated').sum()):,}", "color": "critical"},
    {"label": "Repeat Alert Cases", "value": f"{int(cl_f['repeat_alert_flag'].sum()):,}", "color": "violet"},
])

st.write("")
tab_assigned, tab_pending, tab_closed, tab_trend, tab_repeat = st.tabs(
    ["👤 Assigned", "⏳ Pending", "✅ Closed", "📈 Closure Performance", "🔁 Repeat Alerts"]
)

with tab_assigned:
    section_title("Workload by Analyst")
    workload = cl_f.groupby("assigned_to").agg(
        total_cases=("closure_id", "count"),
        open_cases=("status", lambda s: (s != "Closed").sum()),
        closed_cases=("status", lambda s: (s == "Closed").sum()),
        sla_breaches=("sla_breached", "sum"),
    ).reset_index().sort_values("total_cases", ascending=False)
    if workload.empty:
        empty_state("No assignment data for current filters.")
    else:
        fig = px.bar(workload, x="assigned_to", y=["open_cases", "closed_cases"], barmode="stack",
                     color_discrete_sequence=["#F2A007", "#1B998B"], title="Open vs Closed Cases per Analyst")
        st.plotly_chart(style_fig(fig, height=340), use_container_width=True)
        st.dataframe(workload, use_container_width=True, hide_index=True)
        csv_download_button(workload, "analyst_workload.csv", "Export Workload CSV")

with tab_pending:
    section_title("Pending Queue", "Open, In Progress, Pending Info, and Escalated cases")
    pending = cl_f[cl_f["status"] != "Closed"].copy()
    if pending.empty:
        empty_state("No pending cases match the current filters -- clean queue.")
    else:
        pending["age_hrs"] = ((pd.Timestamp.now() - pending["opened_at"]).dt.total_seconds() / 3600).round(1)
        view = pending[["closure_id", "risk_event_id", "entity_id", "trigger_type", "severity", "status",
                         "assigned_to", "opened_at", "sla_due_at", "age_hrs"]].sort_values("age_hrs", ascending=False)
        view["opened_at"] = view["opened_at"].dt.strftime("%Y-%m-%d %H:%M")
        view["sla_due_at"] = view["sla_due_at"].dt.strftime("%Y-%m-%d %H:%M")
        render_badge_table(view, {"severity": severity_badge, "status": status_badge}, height=420)
        csv_download_button(pending, "pending_cases.csv", "Export Pending Cases CSV")

with tab_closed:
    section_title("Closed Cases", "Resolution outcomes and notes")
    closed = cl_f[cl_f["status"] == "Closed"].copy()
    if closed.empty:
        empty_state("No closed cases match the current filters.")
    else:
        c1, c2 = st.columns(2)
        with c1:
            fig = px.histogram(closed, x="resolution_time_hrs", nbins=30, color_discrete_sequence=["#3A6EA5"],
                                title="Resolution Time Distribution (hrs)")
            st.plotly_chart(style_fig(fig), use_container_width=True)
        with c2:
            fig = px.box(closed, x="severity", y="resolution_time_hrs", color="severity",
                         color_discrete_map={"Critical": "#D7263D", "High": "#F2A007", "Medium": "#3A6EA5", "Low": "#1B998B"},
                         title="Resolution Time by Severity")
            st.plotly_chart(style_fig(fig, show_legend=False), use_container_width=True)
        view = closed[["closure_id", "risk_event_id", "entity_id", "trigger_type", "severity", "assigned_to",
                        "closed_at", "resolution_time_hrs", "sla_breached", "resolution_notes"]].sort_values("closed_at", ascending=False).head(300)
        view["closed_at"] = view["closed_at"].dt.strftime("%Y-%m-%d %H:%M")
        render_badge_table(view, {"severity": severity_badge}, height=420)
        csv_download_button(closed, "closed_cases.csv", "Export Closed Cases CSV")

with tab_trend:
    section_title("Closure Performance Over Time", "How closure rate, SLA compliance and resolution time evolve week over week")
    trend = closure_performance_trend(cl_f, freq="W")
    if trend.empty:
        empty_state("Not enough data to build a weekly trend for current filters.")
    else:
        c1, c2 = st.columns(2)
        with c1:
            fig = px.line(trend, x="period", y=["closure_rate_pct", "sla_compliance_pct"], markers=True,
                           color_discrete_sequence=["#1B998B", "#3A6EA5"], title="Closure Rate vs SLA Compliance (%)")
            st.plotly_chart(style_fig(fig), use_container_width=True)
        with c2:
            fig = px.bar(trend, x="period", y="avg_resolution_time_hrs", color_discrete_sequence=["#6C63FF"],
                         title="Avg Resolution Time (hrs)")
            st.plotly_chart(style_fig(fig, show_legend=False), use_container_width=True)
        st.dataframe(trend, use_container_width=True, hide_index=True)
        csv_download_button(trend, "closure_performance_trend.csv", "Export Trend CSV")

with tab_repeat:
    section_title("What Causes Repeated Alerts?", "Entities with more than one alert of the same trigger type")
    repeats = repeat_alert_analysis(events[events["risk_event_id"].isin(cl_f["risk_event_id"])], cl_f)
    if repeats.empty:
        empty_state("No repeat-alert patterns detected for the current filters.")
    else:
        st.plotly_chart(
            px.bar(repeats.head(15), x="alert_count", y="entity_id", color="trigger_type", orientation="h",
                   color_discrete_sequence=["#3A6EA5", "#6C63FF", "#1B998B", "#F2A007", "#D7263D"],
                   title="Top Repeat-Alert Entity / Trigger-Type Combinations").update_layout(yaxis=dict(categoryorder="total ascending")),
            use_container_width=True,
        )
        st.dataframe(repeats, use_container_width=True, hide_index=True)
        csv_download_button(repeats, "repeat_alerts.csv", "Export Repeat Alerts CSV")
