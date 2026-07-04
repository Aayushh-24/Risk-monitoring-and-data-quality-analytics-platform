"""
2_Trigger_Monitoring.py -- Page 2
------------------------------------
Alerts feed, trigger-type breakdown, entity risk ranking, and the
Daily / Weekly / Monthly trigger reports required by Phase 3.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from charts import horizontal_rank_bar, severity_bar, style_fig  # noqa: E402
import plotly.express as px  # noqa: E402
from common import (  # noqa: E402
    alert_indicator, csv_download_button, empty_state, ensure_data_ready, inject_global_css,
    kpi_row, load_closure_tracking, load_risk_events, load_transactions, page_header,
    render_badge_table, section_title, severity_badge, sidebar_brand, sidebar_footer_meta,
    sidebar_global_filters,
)

from src.analytics.monitoring_analytics import entity_risk_ranking, pre_incident_patterns  # noqa: E402
from src.risk_engine.trigger_engine import trigger_report  # noqa: E402

st.set_page_config(page_title="Trigger Monitoring | Risk Monitoring Platform", page_icon="🚨", layout="wide")
inject_global_css()
ensure_data_ready()
sidebar_brand()

events = load_risk_events()
transactions = load_transactions()
closure = load_closure_tracking()

if events.empty:
    page_header("Trigger Monitoring", "Automated risk-trigger alerts and breakdowns.", eyebrow="PHASE 3 -- RISK ENGINE")
    empty_state("No risk events found yet. Use the Refresh pipeline button in the sidebar.")
    st.stop()

min_date = events["triggered_at"].min().date()
max_date = events["triggered_at"].max().date()
trigger_types = sorted(events["trigger_type"].unique().tolist())
start, end, severities, trigger_sel = sidebar_global_filters(
    min_date, max_date, show_trigger_type=True, trigger_types=trigger_types
)
entity_query = st.sidebar.text_input("Search entity ID", value="", placeholder="e.g. ENT_0201", key="rp_entity_search_p2")
sidebar_footer_meta()

mask = (events["triggered_at"].dt.date >= start) & (events["triggered_at"].dt.date <= end)
if severities:
    mask &= events["severity"].isin(severities)
if trigger_sel:
    mask &= events["trigger_type"].isin(trigger_sel)
ev_f = events[mask].copy()
if entity_query:
    ev_f = ev_f[ev_f["entity_id"].str.contains(entity_query.strip(), case=False, na=False)]

page_header(
    "Trigger Monitoring",
    "Every alert raised by the automated risk-trigger engine -- high amount, abnormal pattern, "
    "frequency spike, risk-score threshold and failed validation -- with drill-down detail.",
    eyebrow="PHASE 3 -- RISK ENGINE",
)

alert_indicator(int((ev_f["severity"] == "Critical").sum()), "critical alerts match current filters", color="critical")

kpi_row([
    {"label": "Alerts (Filtered)", "value": f"{len(ev_f):,}", "color": "violet"},
    {"label": "Critical", "value": f"{int((ev_f['severity']=='Critical').sum()):,}", "color": "critical"},
    {"label": "High", "value": f"{int((ev_f['severity']=='High').sum()):,}", "color": "high"},
    {"label": "Distinct Entities", "value": f"{ev_f['entity_id'].nunique():,}", "color": "steel"},
])

st.write("")
tab_alerts, tab_breakdown, tab_entities, tab_reports = st.tabs(
    ["🔔 Alerts Feed", "📊 Trigger Breakdown", "🏷️ Entity Risk Ranking", "🗓️ Daily / Weekly / Monthly Reports"]
)

# ---------------------------------------------------------------------------
# Tab 1: Alerts feed + drill-down
# ---------------------------------------------------------------------------
with tab_alerts:
    section_title("Alerts Feed", f"{len(ev_f):,} alerts match current filters")
    if ev_f.empty:
        empty_state("No alerts match the current filters.")
    else:
        display_cols = ["risk_event_id", "triggered_at", "entity_id", "trigger_type", "severity", "risk_score", "description"]
        view = ev_f[display_cols].sort_values("triggered_at", ascending=False).head(300).copy()
        view["triggered_at"] = view["triggered_at"].dt.strftime("%Y-%m-%d %H:%M")
        render_badge_table(view, {"severity": severity_badge}, height=420)
        csv_download_button(ev_f[display_cols], "risk_events_filtered.csv", "Export Alerts CSV")

        st.write("")
        section_title("Drill Down", "Select an alert to inspect the underlying transaction and prior 24h activity")
        chosen_id = st.selectbox("Risk Event ID", options=ev_f["risk_event_id"].sort_values(ascending=False).tolist())
        chosen = ev_f[ev_f["risk_event_id"] == chosen_id].iloc[0]
        txn = transactions[transactions["transaction_id"] == chosen["transaction_id"]]
        cl = closure[closure["risk_event_id"] == chosen_id]

        c1, c2, c3 = st.columns(3)
        with c1:
            st.markdown(f"**Entity:** `{chosen['entity_id']}`")
            st.markdown(f"**Trigger type:** {chosen['trigger_type']}")
            st.markdown(f"**Severity:** {severity_badge(chosen['severity'])}", unsafe_allow_html=True)
        with c2:
            st.markdown(f"**Risk score:** `{chosen['risk_score']:.2f}`")
            if not txn.empty:
                st.markdown(f"**Transaction amount:** `${txn.iloc[0]['amount']:,.2f}`")
            st.markdown(f"**Triggered at:** {chosen['triggered_at']:%Y-%m-%d %H:%M}")
        with c3:
            if not cl.empty:
                row = cl.iloc[0]
                st.markdown(f"**Case status:** {row['status']}")
                st.markdown(f"**Assigned to:** {row['assigned_to']}")
                st.markdown(f"**SLA breached:** {'Yes' if row['sla_breached'] else 'No'}")
        st.info(chosen["description"])

        pattern = pre_incident_patterns(ev_f[ev_f["risk_event_id"] == chosen_id], transactions)
        if not pattern.empty:
            st.markdown("**Pattern in the 24 hours before this alert:**")
            st.dataframe(pattern, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# Tab 2: Trigger breakdown
# ---------------------------------------------------------------------------
with tab_breakdown:
    c1, c2 = st.columns(2)
    with c1:
        section_title("Alerts by Trigger Type")
        type_counts = ev_f["trigger_type"].value_counts().reset_index()
        type_counts.columns = ["trigger_type", "alerts"]
        fig = px.bar(type_counts, x="alerts", y="trigger_type", orientation="h", color="trigger_type",
                     color_discrete_sequence=["#3A6EA5", "#6C63FF", "#1B998B", "#F2A007", "#D7263D"])
        fig.update_layout(yaxis=dict(categoryorder="total ascending"), showlegend=False)
        st.plotly_chart(style_fig(fig, show_legend=False), use_container_width=True)
    with c2:
        section_title("Severity Mix by Trigger Type")
        st.plotly_chart(severity_bar(ev_f, x="trigger_type"), use_container_width=True)

    section_title("Alert Volume Over Time", "Stacked by trigger type")
    ts = ev_f.assign(day=ev_f["triggered_at"].dt.date).groupby(["day", "trigger_type"]).size().reset_index(name="alerts")
    if not ts.empty:
        fig = px.area(ts, x="day", y="alerts", color="trigger_type",
                       color_discrete_sequence=["#3A6EA5", "#6C63FF", "#1B998B", "#F2A007", "#D7263D"])
        st.plotly_chart(style_fig(fig, height=340), use_container_width=True)

# ---------------------------------------------------------------------------
# Tab 3: Entity risk ranking ("which entities trigger highest risk?")
# ---------------------------------------------------------------------------
with tab_entities:
    section_title("Highest-Risk Entities", "Ranked by alert volume and average composite risk score")
    ranking = entity_risk_ranking(ev_f, top_n=20)
    if ranking.empty:
        empty_state("No entity data available for the current filters.")
    else:
        st.plotly_chart(
            horizontal_rank_bar(ranking.head(15), x="total_alerts", y="entity_id", title="Top 15 Entities by Alert Volume"),
            use_container_width=True,
        )
        st.dataframe(
            ranking.rename(columns={
                "entity_id": "Entity", "total_alerts": "Total Alerts", "critical_alerts": "Critical",
                "high_alerts": "High", "avg_risk_score": "Avg Risk Score", "max_risk_score": "Max Risk Score",
                "distinct_trigger_types": "Distinct Trigger Types", "last_alert_at": "Last Alert",
            }),
            use_container_width=True, hide_index=True,
        )
        csv_download_button(ranking, "entity_risk_ranking.csv", "Export Entity Ranking CSV")

# ---------------------------------------------------------------------------
# Tab 4: Daily / Weekly / Monthly trigger reports (Phase 3 deliverable)
# ---------------------------------------------------------------------------
with tab_reports:
    report_freq = st.radio("Report grain", ["Daily", "Weekly", "Monthly"], horizontal=True, key="rp_report_freq")
    freq_map = {"Daily": "D", "Weekly": "W", "Monthly": "M"}
    report = trigger_report(ev_f, freq=freq_map[report_freq])
    section_title(f"{report_freq} Trigger Report")
    if report.empty:
        empty_state("No data for the selected report grain / filters.")
    else:
        pivot = report.pivot_table(index="period", columns="severity", values="alerts", aggfunc="sum").fillna(0)
        fig = px.bar(pivot, color_discrete_map={"Critical": "#D7263D", "High": "#F2A007", "Medium": "#3A6EA5", "Low": "#1B998B"})
        fig.update_layout(barmode="stack")
        st.plotly_chart(style_fig(fig, height=340), use_container_width=True)
        st.dataframe(report, use_container_width=True, hide_index=True)
        csv_download_button(report, f"{report_freq.lower()}_trigger_report.csv", f"Export {report_freq} Report CSV")
