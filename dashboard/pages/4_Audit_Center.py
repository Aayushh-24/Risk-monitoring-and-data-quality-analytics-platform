"""
4_Audit_Center.py -- Page 5
-------------------------------
Export hub + historical/audit log search for Risk, Audit and Compliance
teams: full-text search across every table, CSV export of any view, and the
ML predictive-layer model report (Phase 6).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from charts import style_fig  # noqa: E402
from common import (  # noqa: E402
    csv_download_button, empty_state, ensure_data_ready, inject_global_css, kpi_row,
    load_closure_tracking, load_daily_summary, load_risk_events, load_transactions,
    load_validation_logs, page_header, section_title, sidebar_brand, sidebar_footer_meta,
)

from src import config  # noqa: E402
from src.ml.risk_escalation_model import load_metrics  # noqa: E402

st.set_page_config(page_title="Audit Center | Risk Monitoring Platform", page_icon="🔎", layout="wide")
inject_global_css()
ensure_data_ready()
sidebar_brand()
sidebar_footer_meta()

page_header(
    "Audit Center",
    "Search historical logs across every table, export full audit trails, and review the "
    "predictive risk-escalation model's performance (Phase 6).",
    eyebrow="PHASE 7 -- AUDIT & GOVERNANCE",
)

transactions = load_transactions()
events = load_risk_events()
closure = load_closure_tracking()
validation_logs = load_validation_logs()
daily_summary = load_daily_summary()

kpi_row([
    {"label": "Transactions Logged", "value": f"{len(transactions):,}", "color": "steel"},
    {"label": "Risk Events Logged", "value": f"{len(events):,}", "color": "violet"},
    {"label": "Closure Records", "value": f"{len(closure):,}", "color": "low"},
    {"label": "Validation Log Rows", "value": f"{len(validation_logs):,}", "color": "high"},
])

st.write("")
tab_search, tab_export, tab_model, tab_manifest = st.tabs(
    ["🔍 Historical Log Search", "⬇️ Export Reports", "🤖 Predictive Model Report", "🧾 Run Manifest"]
)

# ---------------------------------------------------------------------------
# Historical log search
# ---------------------------------------------------------------------------
with tab_search:
    section_title("Search Across All Tables", "Full-text search by entity ID, transaction ID, or risk event ID")
    table_choice = st.selectbox("Table", ["transactions", "risk_events", "closure_tracking", "validation_logs", "daily_summary"])
    query = st.text_input("Search term", placeholder="e.g. ENT_0201, or a transaction_id / risk_event_id")

    table_map = {
        "transactions": transactions, "risk_events": events, "closure_tracking": closure,
        "validation_logs": validation_logs, "daily_summary": daily_summary,
    }
    df = table_map[table_choice]
    if query and not df.empty:
        mask = pd.Series(False, index=df.index)
        for col in df.columns:
            try:
                mask |= df[col].astype(str).str.contains(query, case=False, na=False)
            except Exception:
                continue
        result = df[mask]
    else:
        result = df

    if result.empty:
        empty_state("No matching rows.")
    else:
        st.caption(f"{len(result):,} matching rows")
        st.dataframe(result.head(500), use_container_width=True, hide_index=True, height=440)
        csv_download_button(result, f"{table_choice}_search_export.csv", f"Export {table_choice} results")

# ---------------------------------------------------------------------------
# Export hub
# ---------------------------------------------------------------------------
with tab_export:
    section_title("Export Reports", "Download the full audit trail for any table, or the Phase 3 trigger reports")
    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        csv_download_button(transactions, "transactions_full_export.csv", "Transactions")
    with c2:
        csv_download_button(events, "risk_events_full_export.csv", "Risk Events")
    with c3:
        csv_download_button(closure, "closure_tracking_full_export.csv", "Closure Tracking")
    with c4:
        csv_download_button(validation_logs, "validation_logs_full_export.csv", "Validation Logs")
    with c5:
        csv_download_button(daily_summary, "daily_summary_full_export.csv", "Daily Summary")

    st.write("")
    section_title("Pre-generated Trigger Reports", "Written automatically by every pipeline run to reports/generated/")
    for label in ["daily", "weekly", "monthly"]:
        path = config.REPORTS_DIR / f"{label}_trigger_report.csv"
        if path.exists():
            rep = pd.read_csv(path)
            with st.expander(f"{label.title()} Trigger Report ({len(rep):,} rows)"):
                st.dataframe(rep, use_container_width=True, hide_index=True, height=260)
                csv_download_button(rep, f"{label}_trigger_report.csv", f"Export {label.title()} Report")

# ---------------------------------------------------------------------------
# Predictive model report (Phase 6)
# ---------------------------------------------------------------------------
with tab_model:
    section_title("Risk Escalation Model", "RandomForestClassifier predicting whether an open alert will escalate / breach SLA")
    metrics = load_metrics()
    if not metrics:
        empty_state("Model has not been trained yet -- use the Refresh pipeline button in the sidebar.")
    else:
        kpi_row([
            {"label": "Precision", "value": f"{metrics['precision']:.3f}", "color": "steel"},
            {"label": "Recall", "value": f"{metrics['recall']:.3f}", "color": "violet"},
            {"label": "F1 Score", "value": f"{metrics['f1_score']:.3f}", "color": "low"},
            {"label": "ROC-AUC", "value": f"{metrics['roc_auc']:.3f}" if metrics.get("roc_auc") else "n/a", "color": "high"},
        ])
        c1, c2 = st.columns(2)
        with c1:
            cm = metrics.get("confusion_matrix")
            if cm:
                fig = px.imshow(cm, text_auto=True, color_continuous_scale=["#F7F8FA", "#3A6EA5", "#0B132B"],
                                labels=dict(x="Predicted", y="Actual"), x=["No Escalation", "Escalation"],
                                y=["No Escalation", "Escalation"], title="Confusion Matrix")
                st.plotly_chart(style_fig(fig, height=320, show_legend=False), use_container_width=True)
        with c2:
            fi_path = config.MODEL_DIR / "feature_importances.csv"
            if fi_path.exists():
                fi = pd.read_csv(fi_path)
                fig = px.bar(fi, x="importance", y="feature", orientation="h", color="importance",
                             color_continuous_scale=["#BFD3E8", "#3A6EA5", "#0B132B"], title="Feature Importance")
                fig.update_layout(yaxis=dict(categoryorder="total ascending"), coloraxis_showscale=False)
                st.plotly_chart(style_fig(fig, height=320, show_legend=False), use_container_width=True)

        st.caption(
            f"Trained on {metrics['n_train']:,} cases, tested on {metrics['n_test']:,}. "
            f"Escalation base rate in test set: {metrics['positive_rate_test']*100:.1f}%."
        )
        with st.expander("Full scikit-learn classification report"):
            st.json(metrics.get("classification_report", {}))

# ---------------------------------------------------------------------------
# Run manifest
# ---------------------------------------------------------------------------
with tab_manifest:
    section_title("Last Pipeline Run", "Machine-readable manifest written at the end of every run_pipeline.py execution")
    manifest_path = config.REPORTS_DIR / "run_manifest.json"
    if manifest_path.exists():
        with open(manifest_path) as f:
            manifest = json.load(f)
        st.json(manifest)
        csv_download_button(pd.json_normalize(manifest), "run_manifest_flat.csv", "Export Manifest (flattened CSV)")
    else:
        empty_state("No run manifest found yet.")
