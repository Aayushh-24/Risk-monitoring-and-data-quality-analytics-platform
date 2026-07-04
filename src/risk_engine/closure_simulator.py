"""
closure_simulator.py  (Phase 4 -- Monitoring Analytics / Closure Tracking)
------------------------------------------------------------------------------
Simulates a realistic case-management workflow on top of `risk_events`:
analyst assignment, SLA due dates (by severity), and closure outcomes. In a
production deployment this table would instead be written to by the actual
case-management / ticketing system (ServiceNow, Jira, etc.) via its own
ingestion job -- the schema (sql/01_schema.sql::closure_tracking) is designed
to match that integration.
"""
from __future__ import annotations

from datetime import timedelta

import numpy as np
import pandas as pd

from src import config

rng = np.random.default_rng(config.RANDOM_SEED + 1)


def _repeat_alert_flags(events_df: pd.DataFrame) -> pd.Series:
    """True if the same entity had an alert of the same trigger_type in the
    prior 30 days (used to power the 'repeated alerts' analytics question)."""
    df = events_df.sort_values("triggered_at").copy()
    flags = pd.Series(False, index=df.index)
    last_seen: dict[tuple[str, str], pd.Timestamp] = {}
    for idx, row in df.iterrows():
        key = (row["entity_id"], row["trigger_type"])
        prev = last_seen.get(key)
        if prev is not None and (row["triggered_at"] - prev) <= timedelta(days=30):
            flags.loc[idx] = True
        last_seen[key] = row["triggered_at"]
    return flags.reindex(events_df.index)


def simulate_closure_tracking(events_df: pd.DataFrame, as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    if events_df.empty:
        return pd.DataFrame()

    as_of = as_of or pd.Timestamp.now()
    df = events_df.copy()
    df["triggered_at"] = pd.to_datetime(df["triggered_at"])
    df["repeat_alert_flag"] = _repeat_alert_flags(df)

    n = len(df)
    analysts = rng.choice(config.ANALYSTS, size=n)

    # Time-to-assignment: a few minutes to a few hours after the alert fires
    assignment_delay_hrs = rng.exponential(scale=1.5, size=n)
    opened_at = df["triggered_at"] + pd.to_timedelta(assignment_delay_hrs, unit="h")

    sla_hours = df["severity"].map(config.SLA_HOURS_BY_SEVERITY).fillna(72)
    sla_due_at = opened_at + pd.to_timedelta(sla_hours, unit="h")

    # Resolution behaviour: higher severity -> resolved faster on average, but
    # a meaningful share of cases still breach SLA (realistic ops friction).
    severity_speed = df["severity"].map({"Critical": 0.6, "High": 1.0, "Medium": 1.8, "Low": 2.5}).fillna(1.8)
    resolution_hrs = rng.exponential(scale=sla_hours.to_numpy() * 0.55 * severity_speed.to_numpy())

    age_hours = (as_of - opened_at).dt.total_seconds() / 3600
    is_closeable = age_hours > resolution_hrs
    closed_at = pd.Series(pd.NaT, index=df.index)
    closed_at[is_closeable] = (opened_at + pd.to_timedelta(resolution_hrs, unit="h"))[is_closeable]

    status = np.select(
        [
            is_closeable,
            (~is_closeable) & (age_hours > sla_hours.to_numpy()),
            (~is_closeable) & (age_hours > sla_hours.to_numpy() * 0.5),
            (~is_closeable) & (rng.random(n) < 0.08),
        ],
        ["Closed", "Escalated", "In Progress", "Pending Info"],
        default="Open",
    )

    sla_breached = np.where(
        status == "Closed",
        resolution_hrs > sla_hours.to_numpy(),
        age_hours > sla_hours.to_numpy(),
    )

    resolution_time_hrs = np.where(status == "Closed", resolution_hrs, np.nan)

    notes_bank = {
        "Closed": "Investigated, confirmed resolved, case closed within workflow.",
        "Escalated": "SLA breached -- escalated to senior analyst / risk manager.",
        "In Progress": "Under active review by assigned analyst.",
        "Pending Info": "Awaiting additional documentation from business unit.",
        "Open": "Newly assigned, triage pending.",
    }

    closure = pd.DataFrame({
        "risk_event_id": df["risk_event_id"].to_numpy(),
        "status": status,
        "assigned_to": analysts,
        "opened_at": opened_at.to_numpy(),
        "sla_due_at": sla_due_at.to_numpy(),
        "closed_at": closed_at.to_numpy(),
        "resolution_time_hrs": np.round(resolution_time_hrs, 2),
        "sla_breached": sla_breached,
        "resolution_notes": [notes_bank[s] for s in status],
        "repeat_alert_flag": df["repeat_alert_flag"].to_numpy(),
    })
    closure.insert(0, "closure_id", range(1, len(closure) + 1))
    closure["updated_at"] = pd.Timestamp.now()
    return closure


if __name__ == "__main__":
    from src.ingestion.data_loader import build_clean_layer, generate_or_load_raw
    from src.risk_engine.trigger_engine import compute_risk_scores, generate_risk_events

    raw = generate_or_load_raw()
    clean = build_clean_layer(raw)
    scored = compute_risk_scores(clean)
    events = generate_risk_events(scored)
    closure = simulate_closure_tracking(events)
    print(closure["status"].value_counts())
