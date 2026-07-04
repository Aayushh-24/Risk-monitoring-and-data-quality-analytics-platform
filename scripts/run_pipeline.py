"""
run_pipeline.py
----------------
Single entry point that runs the ENTIRE platform end-to-end:

  Phase 1  Data Acquisition         -> raw + clean transaction layers
  Phase 2  Data Quality Validation  -> validation_logs
  Phase 3  Risk Trigger Engine      -> risk_events + daily/weekly/monthly reports
  Phase 4  Monitoring Analytics     -> closure_tracking + daily_summary + KPIs
  Phase 6  Predictive Layer         -> trained risk-escalation model + metrics

All five core tables (transactions, risk_events, closure_tracking,
validation_logs, daily_summary) are written to the database configured by
DATABASE_URL (SQLite by default, Postgres in production -- see src/config.py)
so the Streamlit dashboard (Phase 5) can read them directly.

Run:
    python scripts/run_pipeline.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src import config
from src.analytics import monitoring_analytics as ma
from src.data_quality.validation_engine import overall_quality_metrics, run_validation_engine
from src.ingestion.data_loader import build_clean_layer, generate_or_load_raw
from src.ingestion.schema_validator import validate_raw_schema
from src.ml import risk_escalation_model as ml
from src.reporting.report_generator import (
    export_audit_logs, export_trigger_reports, generate_run_manifest,
)
from src.risk_engine.closure_simulator import simulate_closure_tracking
from src.risk_engine.trigger_engine import compute_risk_scores, generate_risk_events
from src.utils.db import write_df


def _step(title: str):
    print(f"\n{'=' * 78}\n {title}\n{'=' * 78}")


def main() -> dict:
    t0 = time.time()
    stats: dict = {}

    # ---------------------------------------------------------------- Phase 1
    _step("PHASE 1 -- Data Acquisition")
    raw = generate_or_load_raw()
    print(f"Raw layer generated: {len(raw):,} rows -> {config.RAW_TRANSACTIONS_CSV.name}")

    schema_result = validate_raw_schema(raw)
    print(schema_result.summary())
    stats["schema_validation_passed"] = schema_result.passed

    clean = build_clean_layer(raw)
    print(f"Clean layer built:   {len(clean):,} rows -> {config.CLEAN_TRANSACTIONS_CSV.name}")
    stats["raw_rows"] = len(raw)
    stats["clean_rows"] = len(clean)
    stats["duplicates_removed"] = len(raw) - len(clean)

    # ---------------------------------------------------------------- Phase 2
    _step("PHASE 2 -- Data Quality Validation")
    validation_logs = run_validation_engine(raw)
    quality_metrics = overall_quality_metrics(validation_logs)
    print(f"Validation log rows: {len(validation_logs):,} (across {validation_logs['run_date'].nunique()} daily batches)")
    print(f"Completeness {quality_metrics['completeness']}% | Accuracy {quality_metrics['accuracy']}% | "
          f"Consistency {quality_metrics['consistency']}% | Error Rate {quality_metrics['error_rate']}% | "
          f"DQ Score {quality_metrics['dq_score']}")
    stats["quality_metrics"] = quality_metrics

    # ---------------------------------------------------------------- Phase 3
    _step("PHASE 3 -- Risk Trigger Engine")
    scored = compute_risk_scores(clean)
    events = generate_risk_events(scored)
    print(f"Risk events generated: {len(events):,}")
    if not events.empty:
        print(events["trigger_type"].value_counts().to_string())
    stats["total_risk_events"] = len(events)

    report_paths = export_trigger_reports(events)
    print(f"Trigger reports written: {[str(p.name) for p in report_paths.values()]}")

    # ---------------------------------------------------------------- Phase 4
    _step("PHASE 4 -- Monitoring Analytics & Closure Tracking")
    closure = simulate_closure_tracking(events)
    print(f"Closure-tracking rows: {len(closure):,}")
    if not closure.empty:
        print(closure["status"].value_counts().to_string())

    kpis = ma.compute_kpis(events, closure, scored, validation_logs)
    print("\nExecutive KPIs:")
    for k, v in kpis.items():
        print(f"  {k}: {v}")
    stats["kpis"] = kpis

    daily_summary = ma.build_daily_summary(scored, events, closure, validation_logs)
    print(f"\nDaily summary rows: {len(daily_summary):,}")

    # ---------------------------------------------------------------- Phase 6
    _step("PHASE 6 -- Predictive Layer (Risk Escalation Model)")
    features = ml.build_feature_table(events, closure, scored)
    if len(features) >= 50 and features["escalated"].nunique() > 1:
        clf, model_metrics, importances, _ = ml.train_model(features)
        ml.save_artifacts(clf, model_metrics, importances)
        print(f"Model trained on {model_metrics['n_train']:,} rows, tested on {model_metrics['n_test']:,}")
        print(f"Precision: {model_metrics['precision']}  Recall: {model_metrics['recall']}  "
              f"F1: {model_metrics['f1_score']}  ROC-AUC: {model_metrics['roc_auc']}")
        print("\nFeature importances:")
        print(importances.to_string(index=False))
        stats["model_metrics"] = {k: v for k, v in model_metrics.items() if k != "classification_report"}
    else:
        print("Not enough labeled escalation cases yet to train a reliable model -- skipping.")
        stats["model_metrics"] = None

    # ---------------------------------------------------------------- Persist
    _step("PERSISTING TO DATABASE")
    write_df(scored.drop(columns=["is_anomalous", "frequency_count"], errors="ignore"), "transactions")
    write_df(events, "risk_events")
    write_df(closure, "closure_tracking")
    write_df(validation_logs, "validation_logs")
    write_df(daily_summary, "daily_summary")
    print(f"Tables written to {config.DATABASE_URL}")

    export_audit_logs(scored, events, closure, validation_logs)
    elapsed = round(time.time() - t0, 1)
    stats["pipeline_runtime_seconds"] = elapsed
    manifest_path = generate_run_manifest(stats)
    print(f"\nRun manifest saved to {manifest_path}")
    print(f"\nPipeline completed in {elapsed}s.")
    return stats


if __name__ == "__main__":
    main()
