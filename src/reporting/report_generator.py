"""
report_generator.py  (Phase 3 / Phase 7 -- Reporting & Deliverables)
------------------------------------------------------------------------
Produces the Daily / Weekly / Monthly Trigger Reports required by Phase 3,
plus the CSV exports used by the Audit Center dashboard page. All reports
land in reports/generated/ as CSV (machine-readable / audit trail) so they
can be attached to tickets or emailed without opening the dashboard.
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from src import config
from src.risk_engine.trigger_engine import trigger_report


def export_trigger_reports(events_df: pd.DataFrame) -> dict:
    paths = {}
    for label, freq in [("daily", "D"), ("weekly", "W"), ("monthly", "M")]:
        report = trigger_report(events_df, freq=freq)
        path = config.REPORTS_DIR / f"{label}_trigger_report.csv"
        report.to_csv(path, index=False)
        paths[label] = path
    return paths


def export_audit_logs(transactions_df: pd.DataFrame, events_df: pd.DataFrame,
                       closure_df: pd.DataFrame, validation_logs: pd.DataFrame) -> dict:
    paths = {}
    mapping = {
        "transactions": transactions_df,
        "risk_events": events_df,
        "closure_tracking": closure_df,
        "validation_logs": validation_logs,
    }
    for name, df in mapping.items():
        path = config.REPORTS_DIR / f"{name}_export.csv"
        df.to_csv(path, index=False)
        paths[name] = path
    return paths


def generate_run_manifest(stats: dict) -> str:
    """A small machine-readable manifest of the last pipeline run, used by the
    dashboard's Audit Center to show 'last refreshed' info."""
    import json
    path = config.REPORTS_DIR / "run_manifest.json"
    stats = dict(stats)
    stats["generated_at"] = datetime.now().isoformat()
    with open(path, "w") as f:
        json.dump(stats, f, indent=2, default=str)
    return str(path)
