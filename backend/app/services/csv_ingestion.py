from __future__ import annotations

import io
import json
from datetime import datetime, timedelta, timezone
from typing import Any

import pandas as pd
from sqlalchemy.orm import Session

from app.ml.features import RAW_FEATURES
from app.ml.pipeline import pipeline
from app.models import Machine, SensorReading, UploadBatch
from app.services.alerts import evaluate_and_create_alert

COLUMN_ALIASES: dict[str, list[str]] = {
    "air_temp_c": ["air_temp_c", "air_temp", "air temperature", "air temperature [c]", "air temperature [k]", "ambient_temp"],
    "process_temp_c": ["process_temp_c", "process_temp", "process temperature", "process temperature [c]", "process temperature [k]"],
    "rpm": ["rpm", "rotational_speed", "rotational speed", "rotational speed [rpm]", "speed_rpm", "speed"],
    "torque_nm": ["torque_nm", "torque", "torque [nm]"],
    "vibration_mms": ["vibration_mms", "vibration", "vibration [mm/s]", "vib_mms", "rms_vibration"],
    "tool_wear_min": ["tool_wear_min", "tool_wear", "tool wear", "tool wear [min]", "wear_min"],
    "pressure_bar": ["pressure_bar", "pressure", "pressure [bar]", "bar"],
}


def _normalize_col(name: str) -> str:
    return name.strip().lower().replace("_", " ").replace("-", " ")


def resolve_columns(columns: list[str]) -> tuple[dict[str, str], list[str], set[str]]:
    normalized = {_normalize_col(c): c for c in columns}
    mapping: dict[str, str] = {}
    missing: list[str] = []
    kelvin_cols: set[str] = set()

    for canonical, aliases in COLUMN_ALIASES.items():
        matched = None
        for alias in aliases:
            key = _normalize_col(alias)
            if key in normalized:
                matched = normalized[key]
                break
        if matched:
            mapping[canonical] = matched
            if "[k]" in matched.lower():
                kelvin_cols.add(canonical)
        else:
            missing.append(canonical)
    return mapping, missing, kelvin_cols


def ingest_csv_batch(
    db: Session,
    filename: str,
    raw_bytes: bytes,
    target_machine_id: int | None = None,
    persist_readings: bool = False,
) -> dict[str, Any]:
    try:
        df_raw = pd.read_csv(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise ValueError(f"Could not parse CSV file: {exc}") from exc

    if df_raw.empty:
        raise ValueError("Uploaded CSV contains no data rows.")
    if len(df_raw) > 5000:
        raise ValueError("CSV row limit exceeded (max 5,000 rows per batch).")

    mapping, missing, kelvin_cols = resolve_columns(list(df_raw.columns))
    if missing:
        raise ValueError(
            f"Missing required sensor column(s): {', '.join(missing)}. "
            f"Found columns: {', '.join(str(c) for c in df_raw.columns)}"
        )

    cleaned_rows: list[dict[str, float]] = []
    row_errors: list[dict[str, Any]] = []

    for idx, rec in df_raw.iterrows():
        row_num = int(idx) + 2  # CSV header is line 1
        parsed: dict[str, float] = {}
        err_msgs: list[str] = []
        for canonical in RAW_FEATURES:
            src_col = mapping[canonical]
            raw_val = rec[src_col]
            try:
                val = float(raw_val)
                if pd.isna(val):
                    raise ValueError("NaN")
                if canonical in kelvin_cols and val > 150:
                    val -= 273.15
                parsed[canonical] = round(val, 3)
            except Exception:
                err_msgs.append(f"Invalid numeric value '{raw_val}' in {src_col}")
        if err_msgs:
            row_errors.append({"row": row_num, "errors": err_msgs})
        else:
            cleaned_rows.append(parsed)

    if not cleaned_rows:
        raise ValueError("No valid numeric sensor rows found in uploaded CSV.")

    machine: Machine | None = None
    baseline = None
    if target_machine_id is not None:
        machine = db.query(Machine).filter(Machine.id == target_machine_id).first()
        if machine:
            baseline = json.loads(machine.baseline_json)

    df_clean = pd.DataFrame(cleaned_rows)
    threshold = pipeline.get_threshold()
    predictions = pipeline.predict_batch(df_clean, baseline=baseline, threshold=threshold)

    now = datetime.now(timezone.utc)
    scored_rows: list[dict[str, Any]] = []
    anomalies_count = 0
    critical_count = 0
    watch_count = 0
    healthy_count = 0

    for i, (sensor_row, pred) in enumerate(zip(cleaned_rows, predictions)):
        if pred["is_anomaly"]:
            anomalies_count += 1
        if pred["status"] == "CRITICAL":
            critical_count += 1
        elif pred["status"] == "WATCH":
            watch_count += 1
        else:
            healthy_count += 1

        if persist_readings and machine is not None:
            ts = now - timedelta(minutes=(len(cleaned_rows) - 1 - i) * 5)
            sr = SensorReading(
                machine_id=machine.id,
                recorded_at=ts,
                air_temp_c=sensor_row["air_temp_c"],
                process_temp_c=sensor_row["process_temp_c"],
                rpm=sensor_row["rpm"],
                torque_nm=sensor_row["torque_nm"],
                vibration_mms=sensor_row["vibration_mms"],
                tool_wear_min=sensor_row["tool_wear_min"],
                pressure_bar=sensor_row["pressure_bar"],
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
                source="csv_upload",
            )
            db.add(sr)
            db.flush()
            if i == len(cleaned_rows) - 1:
                machine.status = pred["status"]
                machine.health_score = pred["health_score"]
                machine.failure_probability = pred["failure_probability"]
                machine.anomaly_score = pred["anomaly_score"]
                machine.is_anomaly = pred["is_anomaly"]
                machine.likely_failure_mode = pred["predicted_failure_mode"]
                machine.top_drivers_json = json.dumps(pred["top_drivers"])
                machine.recommended_action = pred["recommended_action"]
                machine.last_reading_at = ts
            if pred["status"] == "CRITICAL" or pred["is_anomaly"]:
                evaluate_and_create_alert(db, machine, sr, pred, threshold)

        scored_rows.append(
            {
                "row_index": i + 1,
                **sensor_row,
                "health_score": pred["health_score"],
                "status": pred["status"],
                "failure_probability_pct": pred["failure_probability_pct"],
                "anomaly_score": pred["anomaly_score"],
                "is_anomaly": pred["is_anomaly"],
                "predicted_failure_mode": pred["predicted_failure_mode"],
                "top_driver": pred["top_drivers"][0]["summary"] if pred["top_drivers"] else "—",
                "recommended_action": pred["recommended_action"],
            }
        )

    avg_health = round(sum(r["health_score"] for r in scored_rows) / len(scored_rows), 1)
    batch = UploadBatch(
        filename=filename,
        machine_code=machine.code if machine else None,
        row_count=len(df_raw),
        valid_rows=len(cleaned_rows),
        anomalies_detected=anomalies_count,
        critical_count=critical_count,
        watch_count=watch_count,
        avg_health_score=avg_health,
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)

    return {
        "batch_id": batch.id,
        "filename": filename,
        "machine_code": machine.code if machine else None,
        "persisted": bool(persist_readings and machine is not None),
        "column_mapping": mapping,
        "summary": {
            "total_rows": len(df_raw),
            "valid_rows": len(cleaned_rows),
            "error_rows": len(row_errors),
            "healthy_count": healthy_count,
            "watch_count": watch_count,
            "critical_count": critical_count,
            "anomalies_detected": anomalies_count,
            "avg_health_score": avg_health,
        },
        "row_errors": row_errors[:25],
        "results": scored_rows[:250],
    }
