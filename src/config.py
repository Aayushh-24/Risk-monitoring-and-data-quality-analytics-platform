"""
config.py
---------
Single source of truth for paths, database settings and tunable thresholds
used across the Risk Monitoring & Data Quality Analytics Platform.

Centralizing configuration here means every module (ingestion, data quality,
risk engine, ML, dashboard) reads the same constants instead of hard-coding
values in five different places.
"""
from __future__ import annotations

import os
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
ROOT_DIR = Path(__file__).resolve().parents[1]          # project root
DATA_DIR = ROOT_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
CLEAN_DIR = DATA_DIR / "clean"
DB_DIR = DATA_DIR / "db"
REPORTS_DIR = ROOT_DIR / "reports" / "generated"
MODEL_DIR = ROOT_DIR / "src" / "ml" / "artifacts"

for _p in (RAW_DIR, CLEAN_DIR, DB_DIR, REPORTS_DIR, MODEL_DIR):
    _p.mkdir(parents=True, exist_ok=True)

RAW_TRANSACTIONS_CSV = RAW_DIR / "creditcard_raw.csv"
CLEAN_TRANSACTIONS_CSV = CLEAN_DIR / "transactions.csv"

# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------
# The platform is designed to run against PostgreSQL in production (see
# sql/01_schema.sql for the Postgres DDL used on deployment). For local /
# Streamlit Cloud demo purposes -- so the project runs with zero external
# infra -- it defaults to a bundled SQLite file with an identical schema.
#
# To point the whole pipeline at a real Postgres instance, simply set the
# DATABASE_URL environment variable, e.g.:
#   postgresql+psycopg2://user:password@host:5432/risk_platform
SQLITE_PATH = DB_DIR / "risk_platform.db"
DEFAULT_SQLITE_URL = f"sqlite:///{SQLITE_PATH}"
DATABASE_URL = os.environ.get("DATABASE_URL", DEFAULT_SQLITE_URL)

# ---------------------------------------------------------------------------
# Synthetic data generation
# ---------------------------------------------------------------------------
N_TRANSACTIONS = int(os.environ.get("N_TRANSACTIONS", 50_000))
N_ENTITIES = 500              # synthetic card / merchant entities
FRAUD_RATE = 0.0035           # ~0.35%, in line with the real Kaggle dataset (0.172%) scaled up slightly
RANDOM_SEED = 42

# Deliberately injected data-quality issues (raw layer only -- cleaned in Phase 1/2)
MISSING_VALUE_RATE = 0.015
DUPLICATE_RATE = 0.004
INVALID_VALUE_RATE = 0.003

# ---------------------------------------------------------------------------
# Risk trigger thresholds  (Phase 3)
# ---------------------------------------------------------------------------
HIGH_AMOUNT_PERCENTILE = 95          # amount above this percentile -> high amount trigger
HIGH_AMOUNT_HARD_FLOOR = 800.0       # absolute floor in USD regardless of percentile
RISK_SCORE_THRESHOLD = 70            # 0-100 composite score
FREQUENCY_SPIKE_WINDOW_MIN = 60      # rolling window, minutes
FREQUENCY_SPIKE_COUNT = 4            # >= this many txns per entity in window
ANOMALY_CONTAMINATION = 0.01         # IsolationForest expected anomaly fraction

SEVERITY_BANDS = {
    # (low_percentile, high_percentile] of risk_score rank across ALL transactions.
    # e.g. a transaction in the top 1% of risk scores is "Critical" regardless
    # of the absolute score value -- this is how risk teams actually calibrate
    # alert tiers, and it guarantees a meaningful mix of severities.
    "Critical": (99, 100),
    "High": (95, 99),
    "Medium": (80, 95),
    "Low": (0, 80),
}

# ---------------------------------------------------------------------------
# Closure / SLA tracking (Phase 4)
# ---------------------------------------------------------------------------
SLA_HOURS_BY_SEVERITY = {
    "Critical": 4,
    "High": 24,
    "Medium": 72,
    "Low": 120,
}
CLOSURE_STATUSES = ["Open", "In Progress", "Pending Info", "Closed", "Escalated"]
ANALYSTS = [
    "A. Mensah", "R. Iyer", "C. Novak", "S. Dube", "J. Okafor",
    "L. Park", "M. Haddad", "T. Romero", "P. Singh", "K. Larsen",
]

# ---------------------------------------------------------------------------
# Data quality scoring weights (Phase 2)
# ---------------------------------------------------------------------------
DQ_WEIGHTS = {
    "completeness": 0.30,
    "accuracy": 0.30,
    "consistency": 0.25,
    "error_rate": 0.15,   # contributes inversely (1 - error_rate)
}
