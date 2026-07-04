"""
common.py
----------
Shared utilities for every Streamlit dashboard page: theming / CSS injection,
cached data access against the platform database, and reusable UI
components (KPI tiles, severity badges, filter widgets, CSV export buttons).

Design system
-------------
Palette  : Ink #0B132B (headers/sidebar) | Canvas #F7F8FA (background)
           Slate #1C2541 (text) | Steel #3A6EA5 (primary accent)
           Risk Red #D7263D (critical) | Amber #F2A007 (high/warning)
           Teal #1B998B (healthy/closed) | Violet #6C63FF (data quality accent)
Type     : Inter (UI/body) + IBM Plex Mono (KPI numbers & tabular data --
           the "control-room ledger" signature of this platform)
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src import config  # noqa: E402
from src.utils.db import get_engine, read_sql, table_exists  # noqa: E402

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

COLORS = {
    "ink": "#0B132B",
    "canvas": "#F7F8FA",
    "panel": "#FFFFFF",
    "slate": "#1C2541",
    "muted": "#5C6784",
    "steel": "#3A6EA5",
    "critical": "#D7263D",
    "high": "#F2A007",
    "medium": "#3A6EA5",
    "low": "#1B998B",
    "violet": "#6C63FF",
    "border": "#E4E7EE",
}

SEVERITY_COLOR = {
    "Critical": COLORS["critical"],
    "High": COLORS["high"],
    "Medium": COLORS["medium"],
    "Low": COLORS["low"],
}

STATUS_COLOR = {
    "Closed": COLORS["low"],
    "Open": COLORS["steel"],
    "In Progress": COLORS["violet"],
    "Pending Info": COLORS["high"],
    "Escalated": COLORS["critical"],
}


# ---------------------------------------------------------------------------
# Theming
# ---------------------------------------------------------------------------
def inject_global_css() -> None:
    css_path = ASSETS_DIR / "styles.css"
    css = css_path.read_text() if css_path.exists() else ""

    font_import = (
        "@import url('https://fonts.googleapis.com/css2?"
        "family=Inter:wght@400;500;600;700;800&"
        "family=IBM+Plex+Mono:wght@400;500;600;700&display=swap');"
    )

    style_block = f"<style>{font_import}\n{css}</style>"

    # st.html() renders raw HTML/CSS as a true <style>/<head> injection rather
    # than through the markdown -> sanitized-iframe pipeline, so it can never
    # be displayed back to the user as literal text. Falls back to the old
    # markdown approach only on Streamlit versions that predate st.html().
    if hasattr(st, "html"):
        st.html(style_block)
    else:
        st.markdown(style_block, unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "", eyebrow: str = "") -> None:
    eyebrow_html = f'<div class="rp-eyebrow">{eyebrow}</div>' if eyebrow else ""
    st.markdown(
        f"""
        <div class="rp-page-header">
            {eyebrow_html}
            <h1>{title}</h1>
            <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Data access (cached)
# ---------------------------------------------------------------------------
def ensure_data_ready() -> bool:
    """First-run convenience: if the database hasn't been populated yet,
    run the full pipeline once so the dashboard works immediately after
    `pip install -r requirements.txt && streamlit run dashboard/app.py`."""
    required = ["transactions", "risk_events", "closure_tracking", "validation_logs", "daily_summary"]
    if all(table_exists(t) for t in required):
        return True

    with st.spinner("First run detected -- generating the data layer, running the risk engine, "
                     "and training the predictive model (about 15-30 seconds)..."):
        sys.path.insert(0, str(ROOT_DIR / "scripts"))
        import run_pipeline
        run_pipeline.main()
    st.cache_data.clear()
    return True


@st.cache_data(ttl=600, show_spinner=False)
def load_transactions() -> pd.DataFrame:
    df = read_sql("SELECT * FROM transactions")
    df["txn_timestamp"] = pd.to_datetime(df["txn_timestamp"])
    if "is_fraud_label" in df.columns:
        df["is_fraud_label"] = df["is_fraud_label"].astype(bool)
    return df


@st.cache_data(ttl=600, show_spinner=False)
def load_risk_events() -> pd.DataFrame:
    df = read_sql("SELECT * FROM risk_events")
    if not df.empty:
        df["triggered_at"] = pd.to_datetime(df["triggered_at"])
        df["detection_date"] = pd.to_datetime(df["detection_date"])
    return df


@st.cache_data(ttl=600, show_spinner=False)
def load_closure_tracking() -> pd.DataFrame:
    df = read_sql("SELECT * FROM closure_tracking")
    if not df.empty:
        df["opened_at"] = pd.to_datetime(df["opened_at"])
        df["sla_due_at"] = pd.to_datetime(df["sla_due_at"])
        df["closed_at"] = pd.to_datetime(df["closed_at"])
        df["sla_breached"] = df["sla_breached"].astype(bool)
    return df


@st.cache_data(ttl=600, show_spinner=False)
def load_validation_logs() -> pd.DataFrame:
    df = read_sql("SELECT * FROM validation_logs")
    if not df.empty:
        df["run_date"] = pd.to_datetime(df["run_date"])
    return df


@st.cache_data(ttl=600, show_spinner=False)
def load_daily_summary() -> pd.DataFrame:
    df = read_sql("SELECT * FROM daily_summary")
    if not df.empty:
        df["summary_date"] = pd.to_datetime(df["summary_date"])
    return df


def refresh_all_caches() -> None:
    st.cache_data.clear()


# ---------------------------------------------------------------------------
# Reusable UI components
# ---------------------------------------------------------------------------
def kpi_row(items: list[dict]) -> None:
    """items: [{"label": "Total Alerts", "value": "1,531", "delta": "+4.2%",
                "delta_positive": False, "color": "steel"}]"""
    cols = st.columns(len(items))
    for col, item in zip(cols, items):
        color = COLORS.get(item.get("color", "steel"), COLORS["steel"])
        delta = item.get("delta")
        delta_html = ""
        if delta:
            sentiment = "rp-delta-bad" if item.get("delta_positive") is False else "rp-delta-good"
            delta_html = f'<div class="rp-kpi-delta {sentiment}">{delta}</div>'
        with col:
            st.markdown(
                f"""
                <div class="rp-kpi-card" style="border-left-color:{color}">
                    <div class="rp-kpi-label">{item['label']}</div>
                    <div class="rp-kpi-value">{item['value']}</div>
                    {delta_html}
                </div>
                """,
                unsafe_allow_html=True,
            )


def severity_badge(severity: str) -> str:
    color = SEVERITY_COLOR.get(severity, COLORS["muted"])
    return f'<span class="rp-badge" style="background:{color}1A;color:{color};border:1px solid {color}40">{severity}</span>'

def status_badge(status: str) -> str:
    color = STATUS_COLOR.get(status, COLORS["muted"])
    return f'<span class="rp-badge" style="background:{color}1A;color:{color};border:1px solid {color}40">{status}</span>'


def render_badge_table(df: pd.DataFrame, badge_cols: dict, height: int = 420) -> None:
    """Renders a DataFrame as styled HTML with colored badge columns
    (badge_cols maps column name -> badge function)."""
    display_df = df.copy()
    for col, fn in badge_cols.items():
        if col in display_df.columns:
            display_df[col] = display_df[col].apply(fn)
    html_table = display_df.to_html(escape=False, index=False, classes="rp-table")
    st.markdown(f'<div class="rp-table-wrap" style="max-height:{height}px;overflow:auto">{html_table}</div>',
                unsafe_allow_html=True)


def csv_download_button(df: pd.DataFrame, filename: str, label: str = "Export CSV") -> None:
    st.download_button(
        label=f"⬇ {label}",
        data=df.to_csv(index=False).encode("utf-8"),
        file_name=filename,
        mime="text/csv",
        use_container_width=False,
    )


def empty_state(message: str, icon: str = "i") -> None:
    st.markdown(
        f"""<div class="rp-empty-state"><div class="rp-empty-icon">{icon}</div><div>{message}</div></div>""",
        unsafe_allow_html=True,
    )


def alert_indicator(count: int, label: str, color: str = "critical") -> None:
    if count <= 0:
        return
    c = COLORS.get(color, COLORS["critical"])
    st.markdown(
        f"""<div class="rp-alert-strip" style="border-color:{c};color:{c}">
        <span class="rp-alert-dot" style="background:{c}"></span>{count} {label}</div>""",
        unsafe_allow_html=True,
    )


def section_title(text: str, helper: str = "") -> None:
    helper_html = f'<span class="rp-section-helper">{helper}</span>' if helper else ""
    st.markdown(f'<div class="rp-section-title">{text}{helper_html}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Sidebar: brand block + shared filters
# ---------------------------------------------------------------------------
def sidebar_brand() -> None:
    st.sidebar.markdown(
        """
        <div class="rp-brand">
            <div class="rp-brand-mark">RM</div>
            <div class="rp-brand-title">Risk Monitoring &amp;<br/>Data Quality Platform</div>
            <div class="rp-brand-sub">Operational Risk Control Center</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def sidebar_footer_meta() -> None:
    from src.ml.risk_escalation_model import load_metrics
    import json
    manifest_path = config.REPORTS_DIR / "run_manifest.json"
    refreshed = "n/a"
    if manifest_path.exists():
        try:
            with open(manifest_path) as f:
                m = json.load(f)
            refreshed = pd.to_datetime(m.get("generated_at")).strftime("%b %d, %Y %H:%M")
        except Exception:
            pass
    st.sidebar.markdown("---")
    st.sidebar.markdown(
        f"""<div class="rp-sidebar-meta">
        <b>Data layer:</b> {('PostgreSQL' if not config.DATABASE_URL.startswith('sqlite') else 'SQLite (demo)')}<br/>
        <b>Last refreshed:</b> {refreshed}<br/>
        <b>Engine version:</b> v1.0
        </div>""",
        unsafe_allow_html=True,
    )
    if st.sidebar.button("↻ Refresh pipeline", use_container_width=True, help="Re-run ingestion, validation, risk scoring and the predictive model"):
        refresh_all_caches()
        sys.path.insert(0, str(ROOT_DIR / "scripts"))
        import importlib
        import run_pipeline
        importlib.reload(run_pipeline)
        with st.spinner("Re-running the full pipeline..."):
            run_pipeline.main()
        refresh_all_caches()
        st.rerun()


def sidebar_global_filters(min_date, max_date, show_severity: bool = True,
                            show_trigger_type: bool = False, trigger_types: list | None = None):
    st.sidebar.markdown("### Filters")
    date_range = st.sidebar.date_input(
        "Date range", value=(min_date, max_date), min_value=min_date, max_value=max_date, key="rp_date_range",
    )
    if isinstance(date_range, tuple) and len(date_range) == 2:
        start, end = date_range
    else:
        start, end = min_date, max_date

    severities = None
    if show_severity:
        severities = st.sidebar.multiselect(
            "Severity", ["Critical", "High", "Medium", "Low"],
            default=["Critical", "High", "Medium", "Low"], key="rp_severity_filter",
        )

    trigger_sel = None
    if show_trigger_type and trigger_types:
        trigger_sel = st.sidebar.multiselect(
            "Trigger type", trigger_types, default=trigger_types, key="rp_trigger_filter",
        )

    return start, end, severities, trigger_sel


def entity_search_box(label: str = "Search entity ID") -> str:
    return st.sidebar.text_input(label, value="", placeholder="e.g. ENT_0201", key="rp_entity_search")
