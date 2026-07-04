"""
trigger_engine.py  (Phase 3 -- Risk Trigger Engine)
-------------------------------------------------------
Computes a composite 0-100 risk_score for every clean transaction, then
evaluates five independent trigger conditions against it. Any condition that
fires produces one row in `risk_events`.

Trigger conditions:
  1. High transaction amount      -> percentile + absolute floor
  2. Abnormal pattern              -> IsolationForest anomaly detector
  3. Frequency spike                -> rolling-window transaction count per entity
  4. Risk score threshold           -> composite score >= RISK_SCORE_THRESHOLD
  5. Failed validation              -> row was repaired by the Phase 2 / cleaning layer
"""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import MinMaxScaler

from src import config


def _severity_for_percentile(pct: float) -> str:
    """Severity is assigned by where a transaction's risk_score ranks against
    the WHOLE transaction population (percentile), not an absolute cutoff.
    This mirrors how risk teams actually calibrate alert tiers (e.g. 'top 1%
    of scores = Critical') and guarantees a stable, meaningful mix of
    severities regardless of how the underlying score is scaled."""
    for label, (low, high) in config.SEVERITY_BANDS.items():
        if low <= pct <= high:
            return label
    return "Low"


def _frequency_spike_counts(df: pd.DataFrame) -> pd.Series:
    """For each transaction, count how many other transactions by the same
    entity fall within the trailing FREQUENCY_SPIKE_WINDOW_MIN window."""
    sorted_df = df.sort_values("txn_timestamp").reset_index()  # keeps original index in column 'index'
    n = len(sorted_df)
    counts = np.zeros(n, dtype=int)
    window = pd.Timedelta(minutes=config.FREQUENCY_SPIKE_WINDOW_MIN)

    for _, grp in sorted_df.groupby("entity_id"):
        times = grp["txn_timestamp"].to_numpy()
        positions = grp.index.to_numpy()  # row positions within sorted_df (0..n-1)
        ptr = 0
        for i in range(len(times)):
            while times[i] - times[ptr] > window:
                ptr += 1
            counts[positions[i]] = i - ptr + 1

    result = pd.Series(counts, index=sorted_df["index"])
    return result.reindex(df.index)


def compute_risk_scores(transactions: pd.DataFrame) -> pd.DataFrame:
    """Adds anomaly_score, frequency_count and a composite risk_score column."""
    df = transactions.copy()
    df["txn_timestamp"] = pd.to_datetime(df["txn_timestamp"])

    # --- Abnormal pattern detection (unsupervised, feature = pca mean/std + amount) ---
    feat = df[["amount", "pca_feature_mean", "pca_feature_std"]].fillna(0)
    iso = IsolationForest(
        n_estimators=200, contamination=config.ANOMALY_CONTAMINATION,
        random_state=config.RANDOM_SEED,
    )
    iso.fit(feat)
    raw_scores = -iso.score_samples(feat)  # higher = more anomalous
    df["anomaly_score"] = MinMaxScaler().fit_transform(raw_scores.reshape(-1, 1)).ravel()
    df["is_anomalous"] = iso.predict(feat) == -1

    # --- Frequency spike count ---
    df["frequency_count"] = _frequency_spike_counts(df)

    # --- Composite risk score (0-100) ---
    amount_pct = df["amount"].rank(pct=True) * 100
    freq_score = np.minimum(df["frequency_count"] / config.FREQUENCY_SPIKE_COUNT, 1.5) / 1.5 * 100
    anomaly_pct = df["anomaly_score"] * 100
    validation_penalty = np.where(df["data_quality_flag"] == "REPAIRED", 100, 0)

    df["risk_score"] = (
        0.35 * amount_pct + 0.35 * anomaly_pct + 0.20 * freq_score + 0.10 * validation_penalty
    ).round(2)
    # Population-relative rank used for severity banding (see _severity_for_percentile)
    df["risk_percentile"] = (df["risk_score"].rank(pct=True) * 100).round(2)

    return df


def generate_risk_events(scored_df: pd.DataFrame) -> pd.DataFrame:
    """Evaluates the 5 trigger conditions and returns the risk_events DataFrame."""
    df = scored_df.copy()
    high_amount_threshold = max(
        df["amount"].quantile(config.HIGH_AMOUNT_PERCENTILE / 100), config.HIGH_AMOUNT_HARD_FLOOR
    )

    events = []

    def _add(mask: pd.Series, trigger_type: str, desc_fn):
        subset = df[mask]
        for _, row in subset.iterrows():
            score = float(row["risk_score"])
            pct = float(row["risk_percentile"])
            events.append({
                "transaction_id": row["transaction_id"],
                "entity_id": row["entity_id"],
                "trigger_type": trigger_type,
                "severity": _severity_for_percentile(pct),
                "risk_score": round(score, 2),
                "description": desc_fn(row),
                "triggered_at": row["txn_timestamp"],
                "detection_date": pd.to_datetime(row["txn_timestamp"]).date(),
            })

    _add(
        df["amount"] >= high_amount_threshold, "High Amount",
        lambda r: f"Transaction amount ${r['amount']:,.2f} exceeds the {config.HIGH_AMOUNT_PERCENTILE}th percentile threshold (${high_amount_threshold:,.2f}).",
    )
    _add(
        df["is_anomalous"], "Abnormal Pattern",
        lambda r: f"IsolationForest flagged anomalous feature pattern (anomaly score {r['anomaly_score']:.2f}).",
    )
    _add(
        df["frequency_count"] >= config.FREQUENCY_SPIKE_COUNT, "Frequency Spike",
        lambda r: f"Entity {r['entity_id']} made {int(r['frequency_count'])} transactions within {config.FREQUENCY_SPIKE_WINDOW_MIN} minutes.",
    )
    _add(
        df["risk_score"] >= config.RISK_SCORE_THRESHOLD, "Risk Score Threshold",
        lambda r: f"Composite risk score {r['risk_score']:.1f} exceeds threshold ({config.RISK_SCORE_THRESHOLD}).",
    )
    _add(
        df["data_quality_flag"] == "REPAIRED", "Failed Validation",
        lambda r: "Transaction required Phase 2 data-quality repair (missing/invalid value) prior to scoring.",
    )

    events_df = pd.DataFrame(events)
    if events_df.empty:
        return events_df
    events_df = events_df.sort_values("triggered_at").reset_index(drop=True)
    events_df.insert(0, "risk_event_id", range(1, len(events_df) + 1))
    events_df["created_at"] = datetime.now()
    return events_df


def trigger_report(events_df: pd.DataFrame, freq: str = "D") -> pd.DataFrame:
    """Aggregates risk_events into Daily ('D') / Weekly ('W') / Monthly ('M') reports."""
    if events_df.empty:
        return pd.DataFrame(columns=["period", "trigger_type", "severity", "alerts"])
    df = events_df.copy()
    df["triggered_at"] = pd.to_datetime(df["triggered_at"])
    df["period"] = df["triggered_at"].dt.to_period(freq).dt.start_time
    report = (
        df.groupby(["period", "trigger_type", "severity"])
        .size()
        .reset_index(name="alerts")
        .sort_values(["period", "alerts"], ascending=[True, False])
    )
    return report


if __name__ == "__main__":
    from src.ingestion.data_loader import build_clean_layer, generate_or_load_raw

    raw = generate_or_load_raw()
    clean = build_clean_layer(raw)
    scored = compute_risk_scores(clean)
    events = generate_risk_events(scored)
    print(f"Risk events generated: {len(events):,}")
    print(events["trigger_type"].value_counts())
