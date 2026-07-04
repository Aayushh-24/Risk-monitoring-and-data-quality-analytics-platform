"""
risk_escalation_model.py  (Phase 6 -- Predictive Layer)
------------------------------------------------------------
Predicts whether an open risk event will ESCALATE (breach its SLA / be
routed to senior review) using only information available at the moment the
alert fires:
    - amount              transaction amount
    - hour_of_day / day_of_week   derived from the trigger timestamp
    - historical_trigger_count    how many prior alerts this entity already had

Target:
    escalated = 1 if the case's closure outcome was 'Escalated' OR it
                breached its SLA, else 0.

Model: RandomForestClassifier (robust to the mixed numeric/categorical
feature set and gives interpretable feature importances for the dashboard).
"""
from __future__ import annotations

import json

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    classification_report, confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score,
)
from sklearn.model_selection import train_test_split

from src import config

MODEL_PATH = config.MODEL_DIR / "risk_escalation_model.joblib"
METRICS_PATH = config.MODEL_DIR / "model_metrics.json"
FEATURE_IMPORTANCE_PATH = config.MODEL_DIR / "feature_importances.csv"


def build_feature_table(events_df: pd.DataFrame, closure_df: pd.DataFrame,
                         transactions_df: pd.DataFrame) -> pd.DataFrame:
    if events_df.empty or closure_df.empty:
        return pd.DataFrame()

    df = events_df.merge(closure_df, on="risk_event_id", how="inner")
    df = df.merge(
        transactions_df[["transaction_id", "amount"]], on="transaction_id", how="left", suffixes=("", "_tx")
    )
    df["amount"] = df["amount"].fillna(df.get("amount_tx"))
    df["triggered_at"] = pd.to_datetime(df["triggered_at"])
    df = df.sort_values("triggered_at").reset_index(drop=True)

    # historical_trigger_count: cumulative count of PRIOR alerts for this entity
    df["historical_trigger_count"] = df.groupby("entity_id").cumcount()

    df["hour_of_day"] = df["triggered_at"].dt.hour
    df["day_of_week"] = df["triggered_at"].dt.dayofweek
    df["is_weekend"] = df["day_of_week"].isin([5, 6]).astype(int)

    df["escalated"] = ((df["status"] == "Escalated") | (df["sla_breached"] == True)).astype(int)

    feature_cols = ["amount", "hour_of_day", "day_of_week", "is_weekend", "historical_trigger_count", "risk_score"]
    keep = feature_cols + ["escalated", "entity_id", "risk_event_id", "trigger_type", "severity"]
    return df[keep].dropna(subset=feature_cols)


def train_model(feature_df: pd.DataFrame, test_size: float = 0.25):
    feature_cols = ["amount", "hour_of_day", "day_of_week", "is_weekend", "historical_trigger_count", "risk_score"]
    X = feature_df[feature_cols]
    y = feature_df["escalated"]

    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=config.RANDOM_SEED, stratify=y if y.nunique() > 1 else None
    )

    clf = RandomForestClassifier(
        n_estimators=300, max_depth=8, min_samples_leaf=5,
        class_weight="balanced", random_state=config.RANDOM_SEED, n_jobs=-1,
    )
    clf.fit(X_train, y_train)

    y_pred = clf.predict(X_test)
    y_proba = clf.predict_proba(X_test)[:, 1] if len(np.unique(y_test)) > 1 else None

    metrics = {
        "precision": round(float(precision_score(y_test, y_pred, zero_division=0)), 4),
        "recall": round(float(recall_score(y_test, y_pred, zero_division=0)), 4),
        "f1_score": round(float(f1_score(y_test, y_pred, zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_test, y_proba)), 4) if y_proba is not None and y_test.nunique() > 1 else None,
        "n_train": int(len(X_train)),
        "n_test": int(len(X_test)),
        "positive_rate_test": round(float(y_test.mean()), 4),
        "classification_report": classification_report(y_test, y_pred, output_dict=True, zero_division=0),
    }
    cm = confusion_matrix(y_test, y_pred).tolist()
    metrics["confusion_matrix"] = cm

    importances = pd.DataFrame({
        "feature": feature_cols,
        "importance": clf.feature_importances_,
    }).sort_values("importance", ascending=False)

    return clf, metrics, importances, (X_test, y_test, y_pred, y_proba)


def save_artifacts(clf, metrics: dict, importances: pd.DataFrame) -> None:
    joblib.dump(clf, MODEL_PATH)
    with open(METRICS_PATH, "w") as f:
        json.dump(metrics, f, indent=2, default=str)
    importances.to_csv(FEATURE_IMPORTANCE_PATH, index=False)


def load_metrics() -> dict | None:
    if METRICS_PATH.exists():
        with open(METRICS_PATH) as f:
            return json.load(f)
    return None


def predict_escalation_probability(clf, amount: float, hour_of_day: int, day_of_week: int,
                                    historical_trigger_count: int, risk_score: float) -> float:
    is_weekend = int(day_of_week in (5, 6))
    X = pd.DataFrame([{
        "amount": amount, "hour_of_day": hour_of_day, "day_of_week": day_of_week,
        "is_weekend": is_weekend, "historical_trigger_count": historical_trigger_count,
        "risk_score": risk_score,
    }])
    return float(clf.predict_proba(X)[0, 1])


if __name__ == "__main__":
    from src.ingestion.data_loader import build_clean_layer, generate_or_load_raw
    from src.risk_engine.closure_simulator import simulate_closure_tracking
    from src.risk_engine.trigger_engine import compute_risk_scores, generate_risk_events

    raw = generate_or_load_raw()
    clean = build_clean_layer(raw)
    scored = compute_risk_scores(clean)
    events = generate_risk_events(scored)
    closure = simulate_closure_tracking(events)

    features = build_feature_table(events, closure, scored)
    clf, metrics, importances, _ = train_model(features)
    save_artifacts(clf, metrics, importances)
    print(json.dumps({k: v for k, v in metrics.items() if k != "classification_report"}, indent=2))
    print(importances)
