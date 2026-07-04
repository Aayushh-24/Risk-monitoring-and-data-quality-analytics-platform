"""
schema_validator.py  (Phase 1 -- Data Acquisition)
----------------------------------------------------
Structural schema validation run immediately after ingestion and before any
row is allowed into the clean layer. This is distinct from Phase 2's
statistical/data-quality engine: this module asks "is the *shape* of the
data correct?" (right columns, right types, right value domains).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

EXPECTED_RAW_SCHEMA = {
    "Time": "numeric",
    **{f"V{i}": "numeric" for i in range(1, 29)},
    "Amount": "numeric",
    "Class": "numeric",
    "entity_id": "string",
    "txn_timestamp": "datetime",
}


@dataclass
class SchemaValidationResult:
    passed: bool
    issues: list[str] = field(default_factory=list)
    columns_checked: int = 0
    rows_checked: int = 0

    def summary(self) -> str:
        status = "PASS" if self.passed else "FAIL"
        return f"Schema Validation: {status} ({self.columns_checked} columns / {self.rows_checked:,} rows checked, {len(self.issues)} issue(s))"


def validate_raw_schema(df: pd.DataFrame) -> SchemaValidationResult:
    issues: list[str] = []

    # 1. Required columns present
    missing_cols = [c for c in EXPECTED_RAW_SCHEMA if c not in df.columns]
    if missing_cols:
        issues.append(f"Missing required columns: {missing_cols}")

    # 2. Type checks (best-effort, tolerant of NaN-laden raw columns)
    for col, expected in EXPECTED_RAW_SCHEMA.items():
        if col not in df.columns:
            continue
        if expected == "numeric" and not pd.api.types.is_numeric_dtype(df[col]):
            coerced = pd.to_numeric(df[col], errors="coerce")
            bad = coerced.isna().sum() - df[col].isna().sum()
            if bad > 0:
                issues.append(f"Column '{col}' expected numeric, found {bad} non-numeric values")

    # 3. Domain checks
    if "Class" in df.columns:
        bad_class = (~df["Class"].dropna().isin([0, 1])).sum()
        if bad_class:
            issues.append(f"Column 'Class' has {bad_class} values outside {{0,1}}")

    # 4. Row-count sanity
    if len(df) == 0:
        issues.append("Dataset has zero rows")

    result = SchemaValidationResult(
        passed=len(issues) == 0,
        issues=issues,
        columns_checked=len(EXPECTED_RAW_SCHEMA),
        rows_checked=len(df),
    )
    return result


if __name__ == "__main__":
    from src.ingestion.data_loader import load_raw

    raw = load_raw()
    result = validate_raw_schema(raw)
    print(result.summary())
    for issue in result.issues:
        print(" -", issue)
