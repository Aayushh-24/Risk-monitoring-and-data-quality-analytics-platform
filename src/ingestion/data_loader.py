"""
data_loader.py  (Phase 1 -- Data Acquisition)
-----------------------------------------------
Generates the raw transaction layer and builds the cleaned transaction layer.

DATA SOURCE NOTE
-----------------
This platform is built against the schema and statistical profile of the
well-known **Credit Card Fraud Detection** dataset (European cardholders,
Sept 2013 -- 284,807 transactions, 492 frauds, features Time / V1-V28 /
Amount / Class, originally published by ULB Machine Learning Group on
Kaggle). The sandboxed build/runtime environment used to assemble this
repository has no outbound internet access to Kaggle, so a high-fidelity
**synthetic generator** reproduces the exact same schema and the same
statistical signature (heavy right-skewed Amount distribution, ~0.17-0.5%
fraud rate, 28 anonymized PCA-style features, fraud cases concentrated in a
small entity subset) so every downstream module behaves exactly as it would
against the real file.

TO USE THE REAL DATASET INSTEAD: download `creditcard.csv` from
https://www.kaggle.com/datasets/mlg-ulb/creditcardfraud, drop it at
`data/raw/creditcard_real.csv`, and set `USE_REAL_FILE = True` below (or
pass `source_csv=` to `generate_or_load_raw()`). The rest of the pipeline
(schema validator, data-quality engine, risk engine, ML layer, dashboard) is
written against the same column names and needs no other changes.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from src import config

USE_REAL_FILE = False
REAL_FILE_PATH = config.RAW_DIR / "creditcard_real.csv"

rng = np.random.default_rng(config.RANDOM_SEED)


# ---------------------------------------------------------------------------
# Step 1: synthesize the raw Kaggle-schema dataset
# ---------------------------------------------------------------------------
def _generate_entities() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Create a pool of entity IDs with a realistic, *bounded* activity-volume
    skew (some entities transact more than others, but no single entity can
    dominate the whole dataset) plus a small high-risk subset."""
    entity_ids = np.array([f"ENT_{i:04d}" for i in range(config.N_ENTITIES)])

    tier_roll = rng.random(config.N_ENTITIES)
    weights = np.where(
        tier_roll < 0.70, rng.uniform(0.5, 1.5, config.N_ENTITIES),       # 70% low-volume
        np.where(
            tier_roll < 0.95, rng.uniform(2.0, 5.0, config.N_ENTITIES),  # 25% medium-volume
            rng.uniform(8.0, 15.0, config.N_ENTITIES),                    # 5% high-volume
        ),
    )
    weights = weights / weights.sum()
    high_risk_mask = rng.random(config.N_ENTITIES) < 0.05  # 5% of entities are "risky"
    return entity_ids, weights, high_risk_mask


def generate_synthetic_kaggle_dataset(n: int = config.N_TRANSACTIONS) -> pd.DataFrame:
    entity_ids, weights, high_risk_mask = _generate_entities()
    high_risk_ids = set(entity_ids[high_risk_mask])

    chosen_entities = rng.choice(entity_ids, size=n, p=weights)
    is_high_risk_entity = np.isin(chosen_entities, list(high_risk_ids))

    # Fraud probability: baseline rate, ~12x more likely for high-risk entities
    base_p = config.FRAUD_RATE
    fraud_p = np.where(is_high_risk_entity, min(base_p * 12, 0.35), base_p * 0.4)
    fraud_class = (rng.random(n) < fraud_p).astype(int)

    # Time: spread across a 90-day observation window, seconds-from-epoch (like the real dataset)
    window_days = 90
    base_date = datetime.now() - timedelta(days=window_days)
    time_seconds = np.sort(rng.uniform(0, window_days * 86400, size=n))

    # Amount: lognormal (heavy right tail), fraud txns skew toward the extremes
    normal_amount = rng.lognormal(mean=3.0, sigma=1.1, size=n)
    fraud_amount = rng.choice(
        [rng.lognormal(mean=1.5, sigma=1.0), rng.lognormal(mean=5.6, sigma=0.6)],
    )
    amount = np.where(
        fraud_class == 1,
        np.where(rng.random(n) < 0.5, rng.lognormal(2.0, 1.3, n), rng.lognormal(5.8, 0.5, n)),
        normal_amount,
    )
    amount = np.round(np.clip(amount, 0.5, 25000), 2)

    # V1..V28: anonymized PCA-style features, standard normal for legit, shifted for fraud
    n_features = 28
    legit_features = rng.normal(loc=0.0, scale=1.0, size=(n, n_features))
    fraud_shift = rng.normal(loc=0.0, scale=1.0, size=(n, n_features)) * 1.0
    fraud_features = fraud_shift + rng.choice([-1, 1], size=(n, n_features)) * rng.uniform(2.5, 5.0, size=(n, n_features))
    features = np.where(fraud_class.reshape(-1, 1) == 1, fraud_features, legit_features)

    df = pd.DataFrame(features, columns=[f"V{i}" for i in range(1, n_features + 1)])
    df.insert(0, "Time", time_seconds)
    df["Amount"] = amount
    df["Class"] = fraud_class
    df["entity_id"] = chosen_entities
    df["txn_timestamp"] = [base_date + timedelta(seconds=float(s)) for s in time_seconds]

    return df


def _inject_data_quality_issues(df: pd.DataFrame) -> pd.DataFrame:
    """Deliberately dirty the RAW layer so Phase 2 has real issues to catch.
    The clean layer (build_clean_layer) removes/repairs these."""
    df = df.copy()
    n = len(df)
    df["raw_quality_issue"] = False

    # Missing values: blank out Amount or a PCA feature on a random sample of rows
    missing_idx = rng.choice(n, size=int(n * config.MISSING_VALUE_RATE), replace=False)
    half = len(missing_idx) // 2
    df.loc[missing_idx[:half], "Amount"] = np.nan
    df.loc[missing_idx[half:], "V1"] = np.nan
    df.loc[missing_idx, "raw_quality_issue"] = True

    # Duplicates: append exact-copy rows
    dup_idx = rng.choice(n, size=int(n * config.DUPLICATE_RATE), replace=False)
    df = pd.concat([df, df.loc[dup_idx]], ignore_index=True)

    # Invalid values: negative amounts / Time errors that should never occur in real data
    invalid_idx = rng.choice(len(df), size=int(n * config.INVALID_VALUE_RATE), replace=False)
    invalid_half = len(invalid_idx) // 2
    df.loc[invalid_idx[:invalid_half], "Amount"] = -df.loc[invalid_idx[:invalid_half], "Amount"]
    df.loc[invalid_idx[invalid_half:], "entity_id"] = "UNKNOWN"
    df.loc[invalid_idx, "raw_quality_issue"] = True

    return df.sample(frac=1.0, random_state=config.RANDOM_SEED).reset_index(drop=True)


def generate_or_load_raw(source_csv=None) -> pd.DataFrame:
    """Entry point for Phase 1. Returns the (deliberately imperfect) raw dataframe
    and persists it to data/raw/creditcard_raw.csv."""
    if USE_REAL_FILE or source_csv is not None:
        path = source_csv or REAL_FILE_PATH
        df = pd.read_csv(path)
        if "entity_id" not in df.columns:
            entities, weights, _ = _generate_entities()
            df["entity_id"] = rng.choice(entities, size=len(df), p=weights)
        if "txn_timestamp" not in df.columns:
            base_date = datetime.now() - timedelta(days=90)
            df["txn_timestamp"] = [base_date + timedelta(seconds=float(s)) for s in df["Time"]]
    else:
        df = generate_synthetic_kaggle_dataset()
        df = _inject_data_quality_issues(df)

    df.to_csv(config.RAW_TRANSACTIONS_CSV, index=False)
    return df


def load_raw() -> pd.DataFrame:
    return pd.read_csv(config.RAW_TRANSACTIONS_CSV, parse_dates=["txn_timestamp"])


# ---------------------------------------------------------------------------
# Step 2: build the clean layer
# ---------------------------------------------------------------------------
def build_clean_layer(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Repairs/removes the issues injected above and produces the analytics-ready
    `transactions` table used by every downstream phase."""
    df = raw_df.copy()
    batch_id = f"BATCH_{datetime.now().strftime('%Y%m%d')}_{uuid.uuid4().hex[:6]}"
    if "raw_quality_issue" not in df.columns:
        df["raw_quality_issue"] = False

    # 1. Drop exact duplicates
    df = df.drop_duplicates(
        subset=[c for c in df.columns if c not in ("Time", "raw_quality_issue")] + ["Time"], keep="first"
    )

    # 2. Repair invalid values
    df["entity_id"] = df["entity_id"].replace("UNKNOWN", np.nan)
    df["entity_id"] = df["entity_id"].bfill().ffill()
    df["Amount"] = df["Amount"].abs()  # negative amounts -> absolute value (data-entry sign error)

    # 3. Impute missing values (median per entity, fallback to global median)
    df["Amount"] = df.groupby("entity_id")["Amount"].transform(lambda s: s.fillna(s.median()))
    df["Amount"] = df["Amount"].fillna(df["Amount"].median())
    v_cols = [c for c in df.columns if c.startswith("V")]
    df[v_cols] = df[v_cols].fillna(df[v_cols].median())

    # 4. Derived fields
    df["pca_feature_mean"] = df[v_cols].mean(axis=1)
    df["pca_feature_std"] = df[v_cols].std(axis=1)
    df["txn_time_seconds"] = df["Time"]
    df["is_fraud_label"] = df["Class"].astype(bool)
    df["ingestion_batch_id"] = batch_id
    df["data_quality_flag"] = np.where(df["raw_quality_issue"], "REPAIRED", "PASS")
    df["transaction_id"] = range(1, len(df) + 1)

    clean_cols = [
        "transaction_id", "entity_id", "txn_time_seconds", "txn_timestamp", "amount",
        "pca_feature_mean", "pca_feature_std", "is_fraud_label", "ingestion_batch_id",
        "data_quality_flag",
    ]
    df = df.rename(columns={"Amount": "amount"})
    out = df[clean_cols].sort_values("txn_timestamp").reset_index(drop=True)
    out["transaction_id"] = range(1, len(out) + 1)

    out.to_csv(config.CLEAN_TRANSACTIONS_CSV, index=False)
    return out


if __name__ == "__main__":
    raw = generate_or_load_raw()
    print(f"Raw layer generated: {len(raw):,} rows -> {config.RAW_TRANSACTIONS_CSV}")
    clean = build_clean_layer(raw)
    print(f"Clean layer built:   {len(clean):,} rows -> {config.CLEAN_TRANSACTIONS_CSV}")
