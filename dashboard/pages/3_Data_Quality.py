"""
3_Data_Quality.py -- Page 4
-------------------------------
Phase 2 data-quality engine results: missing-value trends, error trends,
and the full validation-log summary (completeness / accuracy / consistency /
error rate / composite DQ score).
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from charts import gauge, style_fig, trend_line  # noqa: E402
from common import (  # noqa: E402
    csv_download_button, empty_state, ensure_data_ready, inject_global_css, kpi_row,
    load_validation_logs, page_header, section_title, sidebar_brand, sidebar_footer_meta,
)

from src.data_quality.validation_engine import overall_quality_metrics  # noqa: E402

st.set_page_config(page_title="Data Quality | Risk Monitoring Platform", page_icon="🧪", layout="wide")
inject_global_css()
ensure_data_ready()
sidebar_brand()

logs = load_validation_logs()

if logs.empty:
    page_header("Data Quality", "Automated validation engine results.", eyebrow="PHASE 2 -- DATA QUALITY ENGINE")
    empty_state("No validation logs found yet. Use the Refresh pipeline button in the sidebar.")
    st.stop()

min_date = logs["run_date"].min().date()
max_date = logs["run_date"].max().date()
st.sidebar.markdown("### Filters")
date_range = st.sidebar.date_input("Date range", value=(min_date, max_date), min_value=min_date, max_value=max_date, key="rp_p4_date")
start, end = (date_range if isinstance(date_range, tuple) and len(date_range) == 2 else (min_date, max_date))
check_sel = st.sidebar.multiselect("Check type", sorted(logs["check_type"].unique().tolist()),
                                    default=sorted(logs["check_type"].unique().tolist()), key="rp_p4_check")
sidebar_footer_meta()

mask = (logs["run_date"].dt.date >= start) & (logs["run_date"].dt.date <= end)
if check_sel:
    mask &= logs["check_type"].isin(check_sel)
logs_f = logs[mask].copy()

page_header(
    "Data Quality",
    "Six automated checks run on every ingestion batch -- missing values, duplicates, outliers, "
    "invalid business rules, consistency, and a weighted composite quality score.",
    eyebrow="PHASE 2 -- DATA QUALITY ENGINE",
)

metrics = overall_quality_metrics(logs_f)
kpi_row([
    {"label": "Completeness", "value": f"{metrics['completeness']:.1f}%", "color": "steel"},
    {"label": "Accuracy", "value": f"{metrics['accuracy']:.1f}%", "color": "low"},
    {"label": "Consistency", "value": f"{metrics['consistency']:.1f}%", "color": "violet"},
    {"label": "Error Rate", "value": f"{metrics['error_rate']:.1f}%", "color": "critical"},
])

gc1, gc2 = st.columns(2)
with gc1:
    st.plotly_chart(gauge(metrics["dq_score"], "Composite Data Quality Score", target=95), use_container_width=True)
with gc2:
    failed_by_check = logs_f.groupby("check_type")["records_failed"].sum().reset_index()
    fig = px.pie(failed_by_check, names="check_type", values="records_failed", hole=0.55,
                 color_discrete_sequence=["#D7263D", "#F2A007", "#3A6EA5", "#6C63FF", "#1B998B"],
                 title="Failed Records by Check Type")
    fig.update_traces(textinfo="percent+label")
    st.plotly_chart(style_fig(fig, height=300), use_container_width=True)

st.write("")
tab_missing, tab_errors, tab_summary = st.tabs(["🕳️ Missing Values", "📉 Error Trends", "📋 Validation Summary"])

with tab_missing:
    section_title("Missing Value Detection", "Completeness % over time, and rows failing the missing-value check")
    missing = logs_f[logs_f["check_type"] == "Missing Values"].sort_values("run_date")
    if missing.empty:
        empty_state("No 'Missing Values' check rows for current filters.")
    else:
        st.plotly_chart(trend_line(missing, x="run_date", y="completeness_pct", title="Daily Completeness %", area=True), use_container_width=True)
        c1, c2 = st.columns(2)
        with c1:
            st.metric("Avg Completeness", f"{missing['completeness_pct'].mean():.2f}%")
        with c2:
            st.metric("Total Missing-Value Failures", f"{int(missing['records_failed'].sum()):,}")
        st.dataframe(missing[["run_date", "records_checked", "records_failed", "completeness_pct", "details"]],
                     use_container_width=True, hide_index=True)

with tab_errors:
    section_title("Error Rate Trend", "Outlier / error rate across all ingestion batches")
    daily = logs_f.drop_duplicates("run_date").sort_values("run_date")
    if daily.empty:
        empty_state("No data for current filters.")
    else:
        st.plotly_chart(
            trend_line(daily, x="run_date", y=["error_rate_pct", "data_quality_score"],
                       title="Error Rate % vs Composite DQ Score"),
            use_container_width=True,
        )
        fig = px.bar(logs_f[logs_f["check_type"] != "Missing Values"], x="run_date", y="records_failed", color="check_type",
                     color_discrete_sequence=["#D7263D", "#F2A007", "#3A6EA5", "#6C63FF"],
                     title="Failed Records per Day by Check Type")
        st.plotly_chart(style_fig(fig, height=340), use_container_width=True)

with tab_summary:
    section_title("Validation Summary", "Full validation log -- one row per (day, check type)")
    st.dataframe(
        logs_f.sort_values(["run_date", "check_type"], ascending=[False, True]),
        use_container_width=True, hide_index=True, height=460,
    )
    csv_download_button(logs_f, "validation_logs_filtered.csv", "Export Validation Logs CSV")
