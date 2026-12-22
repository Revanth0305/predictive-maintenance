from __future__ import annotations

import json
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy.orm import Session

from app.ml.features import RAW_FEATURES, compute_baseline_stats
from app.ml.pipeline import pipeline
from app.ml.synthetic_data import FLEET_PROFILES, generate_machine_history
from app.models import Machine, ModelRun, SensorReading
from app.services.alerts import evaluate_and_create_alert


def record_model_run(db: Session, metrics: dict) -> ModelRun:
    existing = db.query(ModelRun).filter(ModelRun.version == metrics["version"]).first()
    if existing:
        return existing

    db.query(ModelRun).update({ModelRun.is_active: False})
    trained_at = metrics["trained_at"]
    if isinstance(trained_at, str):
        trained_at_dt = datetime.fromisoformat(trained_at.replace("Z", "+00:00"))
    else:
        trained_at_dt = datetime.now(timezone.utc)

    run = ModelRun(
        version=metrics["version"],
        algorithm=metrics["algorithm"],
        trained_at=trained_at_dt,
        n_samples=metrics["n_samples"],
        n_train=metrics["n_train"],
        n_test=metrics["n_test"],
        positive_rate=metrics["positive_rate"],
        default_threshold=metrics["default_threshold"],
        roc_auc=metrics["roc_auc"],
        precision=metrics["precision"],
        recall=metrics["recall"],
        f1=metrics["f1"],
        accuracy=metrics["accuracy"],
        confusion_matrix_json=json.dumps(metrics["confusion_matrix"]),
        roc_curve_json=json.dumps(metrics["roc_curve"]),
        pr_curve_json=json.dumps(metrics["pr_curve"]),
        threshold_metrics_json=json.dumps(metrics["threshold_metrics"]),
        feature_importance_json=json.dumps(metrics["feature_importance"]),
        failure_mode_metrics_json=json.dumps(metrics["failure_mode_metrics"]),
        isolation_stats_json=json.dumps(metrics["isolation_stats"]),
        artifact_path=metrics["artifact_path"],
        is_active=True,
        notes=metrics.get("notes", ""),
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def seed_fleet_if_empty(db: Session) -> None:
    if db.query(Machine).count() > 0:
        return

    threshold = pipeline.get_threshold()

    for idx, profile in enumerate(FLEET_PROFILES):
        history = generate_machine_history(profile, n_points=48, seed=200 + idx * 31)
        df_hist = pd.DataFrame(history)
        # Use first 20 healthy-ish points as machine baseline so drift is accurately measured
        baseline_df = df_hist.iloc[:20][RAW_FEATURES]
        baseline_stats = compute_baseline_stats(baseline_df)

        scores = pipeline.predict_batch(df_hist[RAW_FEATURES], baseline=baseline_stats, threshold=threshold)

        machine = Machine(
            code=profile["code"],
            name=profile["name"],
            machine_type=profile["machine_type"],
            location=profile["location"],
            manufacturer=profile["manufacturer"],
            installed_year=profile["installed_year"],
            baseline_json=json.dumps(baseline_stats),
            nominal_json=json.dumps(profile["nominal"]),
            target_failure_mode=profile["target_failure_mode"],
            degradation_step=0,
        )
        db.add(machine)
        db.flush()

        last_reading_obj: SensorReading | None = None
        last_pred: dict | None = None

        for row, pred in zip(history, scores):
            reading = SensorReading(
                machine_id=machine.id,
                recorded_at=row["recorded_at"],
                air_temp_c=row["air_temp_c"],
                process_temp_c=row["process_temp_c"],
                rpm=row["rpm"],
                torque_nm=row["torque_nm"],
                vibration_mms=row["vibration_mms"],
                tool_wear_min=row["tool_wear_min"],
                pressure_bar=row["pressure_bar"],
                temp_delta_c=pred["temp_delta_c"],
                mechanical_power_kw=pred["mechanical_power_kw"],
                failure_probability=pred["failure_probability"],
                anomaly_score=pred["anomaly_score"],
                is_anomaly=pred["is_anomaly"],
                drift_score=pred["drift_score"],
                health_score=pred["health_score"],
                status=pred["status"],
                predicted_failure_mode=pred["predicted_failure_mode"],
                sensor_drivers_json=json.dumps(pred["top_drivers"]),
                source=row["source"],
            )
            db.add(reading)
            db.flush()
            last_reading_obj = reading
            last_pred = pred

            # Trigger alerts from recent 12 hours only to keep queue realistic and crisp
            if row is history[-12] or row is history[-6] or row is history[-2] or row is history[-1]:
                if pred["status"] in ("CRITICAL", "WATCH") or pred["is_anomaly"]:
                    evaluate_and_create_alert(db, machine, reading, pred, threshold)

        if last_reading_obj and last_pred:
            machine.status = last_pred["status"]
            machine.health_score = last_pred["health_score"]
            machine.failure_probability = last_pred["failure_probability"]
            machine.anomaly_score = last_pred["anomaly_score"]
            machine.is_anomaly = last_pred["is_anomaly"]
            machine.likely_failure_mode = last_pred["predicted_failure_mode"]
            machine.top_drivers_json = json.dumps(last_pred["top_drivers"])
            machine.recommended_action = last_pred["recommended_action"]
            machine.last_reading_at = last_reading_obj.recorded_at

    db.commit()
