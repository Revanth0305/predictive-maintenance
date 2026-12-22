from __future__ import annotations

import csv
import io
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.config import APP_VERSION, CORS_ORIGINS, DEMO_SEED_ON_STARTUP, MAX_UPLOAD_MB
from app.db import SessionLocal, get_db, init_db
from app.ml.features import FEATURE_META, RAW_FEATURES, SENSOR_RANGES
from app.ml.pipeline import pipeline
from app.ml.synthetic_data import generate_degradation_step, get_sample_csv_rows
from app.models import AlertAuditLog, Machine, MaintenanceAlert, ModelRun, SensorReading, UploadBatch
from app.schemas import AlertUpdateRequest, PredictRequest, RetrainRequest, SensorInput, ThresholdUpdateRequest
from app.services.alerts import evaluate_and_create_alert, update_alert_workflow
from app.services.csv_ingestion import ingest_csv_batch
from app.services.exports import build_export
from app.services.seed import record_model_run, seed_fleet_if_empty


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    metrics = pipeline.load_or_train()
    db = SessionLocal()
    try:
        record_model_run(db, metrics)
        if DEMO_SEED_ON_STARTUP:
            seed_fleet_if_empty(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="PulseGuard PdM API",
    description="Industrial Predictive Maintenance & Dual-Model Anomaly Detection API",
    version=APP_VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _serialize_machine(m: Machine, db: Session | None = None, include_spark: bool = False) -> dict[str, Any]:
    out = {
        "id": m.id,
        "code": m.code,
        "name": m.name,
        "machine_type": m.machine_type,
        "location": m.location,
        "manufacturer": m.manufacturer,
        "installed_year": m.installed_year,
        "target_failure_mode": m.target_failure_mode,
        "status": m.status,
        "health_score": round(float(m.health_score), 1),
        "failure_probability": round(float(m.failure_probability), 4),
        "failure_probability_pct": round(float(m.failure_probability) * 100.0, 1),
        "anomaly_score": round(float(m.anomaly_score), 4),
        "is_anomaly": bool(m.is_anomaly),
        "likely_failure_mode": m.likely_failure_mode,
        "top_drivers": json.loads(m.top_drivers_json or "[]"),
        "recommended_action": m.recommended_action,
        "degradation_step": int(m.degradation_step or 0),
        "baseline": json.loads(m.baseline_json or "{}"),
        "nominal": json.loads(m.nominal_json or "{}"),
        "last_reading_at": m.last_reading_at.isoformat() if m.last_reading_at else None,
    }
    if db is not None:
        out["open_alerts_count"] = (
            db.query(MaintenanceAlert)
            .filter(
                MaintenanceAlert.machine_id == m.id,
                MaintenanceAlert.status.in_(["OPEN", "ACKNOWLEDGED", "SCHEDULED"]),
            )
            .count()
        )
    if include_spark and db is not None:
        recent = (
            db.query(SensorReading)
            .filter(SensorReading.machine_id == m.id)
            .order_by(SensorReading.recorded_at.desc())
            .limit(18)
            .all()
        )
        recent.reverse()
        out["sparkline"] = [
            {
                "t": r.recorded_at.strftime("%H:%M"),
                "health_score": r.health_score,
                "is_anomaly": r.is_anomaly,
            }
            for r in recent
        ]
    return out


def _serialize_reading(r: SensorReading) -> dict[str, Any]:
    return {
        "id": r.id,
        "machine_id": r.machine_id,
        "recorded_at": r.recorded_at.isoformat(),
        "air_temp_c": r.air_temp_c,
        "process_temp_c": r.process_temp_c,
        "rpm": r.rpm,
        "torque_nm": r.torque_nm,
        "vibration_mms": r.vibration_mms,
        "tool_wear_min": r.tool_wear_min,
        "pressure_bar": r.pressure_bar,
        "temp_delta_c": r.temp_delta_c,
        "mechanical_power_kw": r.mechanical_power_kw,
        "failure_probability": r.failure_probability,
        "failure_probability_pct": round(r.failure_probability * 100.0, 1),
        "anomaly_score": r.anomaly_score,
        "is_anomaly": bool(r.is_anomaly),
        "drift_score": r.drift_score,
        "health_score": r.health_score,
        "status": r.status,
        "predicted_failure_mode": r.predicted_failure_mode,
        "sensor_drivers": json.loads(r.sensor_drivers_json or "[]"),
        "source": r.source,
    }


def _serialize_alert(a: MaintenanceAlert, machine: Machine | None = None, include_audit: bool = False) -> dict[str, Any]:
    out = {
        "id": a.id,
        "machine_id": a.machine_id,
        "machine_code": machine.code if machine else (a.machine.code if a.machine else ""),
        "machine_name": machine.name if machine else (a.machine.name if a.machine else ""),
        "severity": a.severity,
        "title": a.title,
        "failure_mode": a.failure_mode,
        "message": a.message,
        "trigger_source": a.trigger_source,
        "health_score": round(a.health_score, 1),
        "failure_probability": round(a.failure_probability, 4),
        "failure_probability_pct": round(a.failure_probability * 100.0, 1),
        "anomaly_score": round(a.anomaly_score, 3),
        "top_drivers": json.loads(a.top_drivers_json or "[]"),
        "recommended_action": a.recommended_action,
        "status": a.status,
        "technician_notes": a.technician_notes or "",
        "assigned_to": a.assigned_to or "",
        "scheduled_for": a.scheduled_for.isoformat() if a.scheduled_for else None,
        "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        "occurrence_count": a.occurrence_count,
        "created_at": a.created_at.isoformat(),
        "updated_at": a.updated_at.isoformat(),
    }
    if include_audit:
        logs = sorted(a.audit_logs, key=lambda x: x.created_at, reverse=True)
        out["audit_logs"] = [
            {
                "id": lg.id,
                "from_status": lg.from_status,
                "to_status": lg.to_status,
                "note": lg.note,
                "actor": lg.actor,
                "created_at": lg.created_at.isoformat(),
            }
            for lg in logs
        ]
    return out


def _serialize_model_run(run: ModelRun) -> dict[str, Any]:
    return {
        "id": run.id,
        "version": run.version,
        "algorithm": run.algorithm,
        "trained_at": run.trained_at.isoformat(),
        "n_samples": run.n_samples,
        "n_train": run.n_train,
        "n_test": run.n_test,
        "positive_rate": run.positive_rate,
        "default_threshold": run.default_threshold,
        "active_threshold": pipeline.get_threshold() if run.is_active else run.default_threshold,
        "roc_auc": run.roc_auc,
        "precision": run.precision,
        "recall": run.recall,
        "f1": run.f1,
        "accuracy": run.accuracy,
        "confusion_matrix": json.loads(run.confusion_matrix_json or "{}"),
        "roc_curve": json.loads(run.roc_curve_json or "[]"),
        "pr_curve": json.loads(run.pr_curve_json or "[]"),
        "threshold_metrics": json.loads(run.threshold_metrics_json or "[]"),
        "feature_importance": json.loads(run.feature_importance_json or "[]"),
        "failure_mode_metrics": json.loads(run.failure_mode_metrics_json or "[]"),
        "isolation_stats": json.loads(run.isolation_stats_json or "{}"),
        "is_active": run.is_active,
        "notes": run.notes,
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "service": "PulseGuard PdM",
        "version": APP_VERSION,
        "model_loaded": pipeline.is_loaded,
        "model_version": pipeline.get_active_version(),
        "alert_threshold": pipeline.get_threshold(),
    }


@app.get("/api/meta")
def get_metadata():
    return {
        "raw_features": RAW_FEATURES,
        "feature_meta": FEATURE_META,
        "sensor_ranges": SENSOR_RANGES,
        "alert_threshold": pipeline.get_threshold(),
        "model_version": pipeline.get_active_version(),
    }


@app.get("/api/fleet/summary")
def fleet_summary(db: Session = Depends(get_db)):
    machines = db.query(Machine).order_by(Machine.code.asc()).all()
    total = len(machines)
    healthy = sum(1 for m in machines if m.status == "HEALTHY")
    watch = sum(1 for m in machines if m.status == "WATCH")
    critical = sum(1 for m in machines if m.status == "CRITICAL")
    avg_health = round(sum(m.health_score for m in machines) / total, 1) if total else 0.0

    open_alerts = (
        db.query(MaintenanceAlert)
        .filter(MaintenanceAlert.status.in_(["OPEN", "ACKNOWLEDGED", "SCHEDULED"]))
        .count()
    )
    critical_alerts = (
        db.query(MaintenanceAlert)
        .filter(
            MaintenanceAlert.severity == "CRITICAL",
            MaintenanceAlert.status.in_(["OPEN", "ACKNOWLEDGED", "SCHEDULED"]),
        )
        .count()
    )

    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    anomalies_24h = (
        db.query(SensorReading)
        .filter(SensorReading.is_anomaly.is_(True), SensorReading.recorded_at >= cutoff)
        .count()
    )
    total_readings = db.query(SensorReading).count()

    # Aggregate average fleet health trend across the latest 24 hourly buckets
    trend_buckets: dict[str, list[float]] = {}
    recent_readings = (
        db.query(SensorReading)
        .order_by(SensorReading.recorded_at.desc())
        .limit(total * 24 if total else 24)
        .all()
    )
    for r in recent_readings:
        key = r.recorded_at.strftime("%m/%d %H:00")
        trend_buckets.setdefault(key, []).append(r.health_score)

    fleet_trend = [
        {"time": k, "avg_health": round(sum(vals) / len(vals), 1), "min_health": round(min(vals), 1)}
        for k, vals in sorted(trend_buckets.items())
    ][-24:]

    # Failure mode risk distribution across fleet
    mode_counts: dict[str, int] = {}
    for m in machines:
        mode = m.likely_failure_mode or "Healthy"
        mode_counts[mode] = mode_counts.get(mode, 0) + 1

    return {
        "kpis": {
            "total_machines": total,
            "avg_health_score": avg_health,
            "healthy_count": healthy,
            "watch_count": watch,
            "critical_count": critical,
            "open_alerts": open_alerts,
            "critical_alerts": critical_alerts,
            "anomalies_24h": anomalies_24h,
            "total_readings": total_readings,
        },
        "status_distribution": [
            {"name": "Healthy", "value": healthy, "color": "#10b981"},
            {"name": "Watch", "value": watch, "color": "#f59e0b"},
            {"name": "Critical", "value": critical, "color": "#ef4444"},
        ],
        "failure_mode_distribution": [
            {"mode": k, "count": v} for k, v in sorted(mode_counts.items(), key=lambda x: -x[1])
        ],
        "fleet_trend": fleet_trend,
        "machines": [_serialize_machine(m, db=db, include_spark=True) for m in machines],
        "model_version": pipeline.get_active_version(),
        "alert_threshold": pipeline.get_threshold(),
    }


@app.get("/api/machines")
def list_machines(db: Session = Depends(get_db)):
    machines = db.query(Machine).order_by(Machine.code.asc()).all()
    return [_serialize_machine(m, db=db, include_spark=True) for m in machines]


@app.get("/api/machines/{machine_id}")
def get_machine_detail(
    machine_id: int,
    limit: int = Query(default=64, ge=10, le=200),
    db: Session = Depends(get_db),
):
    machine = db.query(Machine).filter(Machine.id == machine_id).first()
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found.")

    readings = (
        db.query(SensorReading)
        .filter(SensorReading.machine_id == machine_id)
        .order_by(SensorReading.recorded_at.desc())
        .limit(limit)
        .all()
    )
    readings.reverse()

    alerts = (
        db.query(MaintenanceAlert)
        .filter(MaintenanceAlert.machine_id == machine_id)
        .order_by(MaintenanceAlert.updated_at.desc())
        .limit(20)
        .all()
    )

    latest_reading = readings[-1] if readings else None
    return {
        "machine": _serialize_machine(machine, db=db, include_spark=False),
        "latest_reading": _serialize_reading(latest_reading) if latest_reading else None,
        "readings": [_serialize_reading(r) for r in readings],
        "alerts": [_serialize_alert(a, machine=machine) for a in alerts],
    }


def _record_and_score(
    db: Session,
    machine: Machine,
    payload: dict[str, float],
    recorded_at: datetime,
    source: str,
) -> tuple[SensorReading, dict[str, Any], MaintenanceAlert | None]:
    baseline = json.loads(machine.baseline_json or "{}")
    threshold = pipeline.get_threshold()
    pred = pipeline.predict_one(payload, baseline=baseline, threshold=threshold)

    reading = SensorReading(
        machine_id=machine.id,
        recorded_at=recorded_at,
        air_temp_c=payload["air_temp_c"],
        process_temp_c=payload["process_temp_c"],
        rpm=payload["rpm"],
        torque_nm=payload["torque_nm"],
        vibration_mms=payload["vibration_mms"],
        tool_wear_min=payload["tool_wear_min"],
        pressure_bar=payload["pressure_bar"],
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
        source=source,
    )
    db.add(reading)
    db.flush()

    machine.status = pred["status"]
    machine.health_score = pred["health_score"]
    machine.failure_probability = pred["failure_probability"]
    machine.anomaly_score = pred["anomaly_score"]
    machine.is_anomaly = pred["is_anomaly"]
    machine.likely_failure_mode = pred["predicted_failure_mode"]
    machine.top_drivers_json = json.dumps(pred["top_drivers"])
    machine.recommended_action = pred["recommended_action"]
    machine.last_reading_at = recorded_at

    alert = evaluate_and_create_alert(db, machine, reading, pred, threshold)
    db.commit()
    db.refresh(reading)
    db.refresh(machine)
    if alert:
        db.refresh(alert)
    return reading, pred, alert


@app.post("/api/machines/{machine_id}/readings")
def ingest_machine_reading(machine_id: int, req: SensorInput, db: Session = Depends(get_db)):
    machine = db.query(Machine).filter(Machine.id == machine_id).first()
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found.")
    reading, pred, alert = _record_and_score(
        db,
        machine,
        req.model_dump(),
        datetime.now(timezone.utc),
        source="manual",
    )
    return {
        "machine": _serialize_machine(machine, db=db),
        "reading": _serialize_reading(reading),
        "prediction": pred,
        "alert_triggered": _serialize_alert(alert, machine=machine) if alert else None,
    }


@app.post("/api/machines/{machine_id}/simulate-step")
def simulate_degradation_step(
    machine_id: int,
    steps: int = Query(default=1, ge=1, le=6),
    db: Session = Depends(get_db),
):
    machine = db.query(Machine).filter(Machine.id == machine_id).first()
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found.")

    nominal = json.loads(machine.nominal_json or "{}")
    if not nominal:
        raise HTTPException(status_code=400, detail="Machine nominal profile missing.")

    last_reading = (
        db.query(SensorReading)
        .filter(SensorReading.machine_id == machine.id)
        .order_by(SensorReading.recorded_at.desc())
        .first()
    )
    base_ts = last_reading.recorded_at if last_reading else datetime.now(timezone.utc)

    created_readings = []
    last_alert = None
    last_pred = None

    for i in range(steps):
        machine.degradation_step = int(machine.degradation_step or 0) + 1
        next_sensors = generate_degradation_step(
            nominal=nominal,
            target_failure_mode=machine.target_failure_mode,
            step=machine.degradation_step,
            seed=machine.id * 1000 + machine.degradation_step * 17,
        )
        next_ts = base_ts + timedelta(hours=i + 1)
        reading, pred, alert = _record_and_score(db, machine, next_sensors, next_ts, source="simulation")
        created_readings.append(_serialize_reading(reading))
        last_pred = pred
        if alert:
            last_alert = alert

    return {
        "machine": _serialize_machine(machine, db=db),
        "degradation_step": machine.degradation_step,
        "added_readings": created_readings,
        "prediction": last_pred,
        "alert_triggered": _serialize_alert(last_alert, machine=machine) if last_alert else None,
    }


@app.post("/api/machines/{machine_id}/reset-degradation")
def reset_machine_degradation(machine_id: int, db: Session = Depends(get_db)):
    machine = db.query(Machine).filter(Machine.id == machine_id).first()
    if not machine:
        raise HTTPException(status_code=404, detail="Machine not found.")

    # Delete simulated readings & reset step counter, then add one clean nominal reading
    db.query(SensorReading).filter(
        SensorReading.machine_id == machine.id,
        SensorReading.source == "simulation",
    ).delete(synchronize_session=False)
    machine.degradation_step = 0
    db.commit()

    nominal = json.loads(machine.nominal_json or "{}")
    if nominal:
        last = (
            db.query(SensorReading)
            .filter(SensorReading.machine_id == machine.id)
            .order_by(SensorReading.recorded_at.desc())
            .first()
        )
        ts = (last.recorded_at + timedelta(minutes=30)) if last else datetime.now(timezone.utc)
        reading, pred, _ = _record_and_score(db, machine, nominal, ts, source="manual")
        return {
            "machine": _serialize_machine(machine, db=db),
            "reading": _serialize_reading(reading),
            "prediction": pred,
        }

    return {"machine": _serialize_machine(machine, db=db)}


@app.post("/api/predict")
def predict_what_if(req: PredictRequest, db: Session = Depends(get_db)):
    baseline = None
    machine_code = None
    if req.machine_id is not None:
        m = db.query(Machine).filter(Machine.id == req.machine_id).first()
        if m:
            baseline = json.loads(m.baseline_json or "{}")
            machine_code = m.code

    sensors = {k: getattr(req, k) for k in RAW_FEATURES}
    result = pipeline.predict_one(sensors, baseline=baseline, threshold=req.threshold)
    result["machine_code"] = machine_code
    return result


@app.get("/api/alerts")
def list_alerts(
    status: str | None = Query(default=None),
    severity: str | None = Query(default=None),
    machine_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    q = db.query(MaintenanceAlert).join(Machine, MaintenanceAlert.machine_id == Machine.id)
    if status and status.upper() != "ALL":
        q = q.filter(MaintenanceAlert.status == status.upper())
    if severity and severity.upper() != "ALL":
        q = q.filter(MaintenanceAlert.severity == severity.upper())
    if machine_id is not None:
        q = q.filter(MaintenanceAlert.machine_id == machine_id)

    alerts = q.order_by(MaintenanceAlert.updated_at.desc()).all()
    severity_order = {"CRITICAL": 0, "WARNING": 1, "WATCH": 2}
    status_order = {"OPEN": 0, "ACKNOWLEDGED": 1, "SCHEDULED": 2, "RESOLVED": 3}
    alerts.sort(key=lambda a: (status_order.get(a.status, 9), severity_order.get(a.severity, 9), -a.updated_at.timestamp()))

    summary = {
        "total": db.query(MaintenanceAlert).count(),
        "open": db.query(MaintenanceAlert).filter(MaintenanceAlert.status == "OPEN").count(),
        "acknowledged": db.query(MaintenanceAlert).filter(MaintenanceAlert.status == "ACKNOWLEDGED").count(),
        "scheduled": db.query(MaintenanceAlert).filter(MaintenanceAlert.status == "SCHEDULED").count(),
        "resolved": db.query(MaintenanceAlert).filter(MaintenanceAlert.status == "RESOLVED").count(),
        "critical_active": db.query(MaintenanceAlert)
        .filter(
            MaintenanceAlert.severity == "CRITICAL",
            MaintenanceAlert.status.in_(["OPEN", "ACKNOWLEDGED", "SCHEDULED"]),
        )
        .count(),
    }

    return {
        "summary": summary,
        "alerts": [_serialize_alert(a, include_audit=False) for a in alerts],
    }


@app.get("/api/alerts/{alert_id}")
def get_alert_detail(alert_id: int, db: Session = Depends(get_db)):
    alert = db.query(MaintenanceAlert).filter(MaintenanceAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    return _serialize_alert(alert, include_audit=True)


@app.patch("/api/alerts/{alert_id}")
def patch_alert(alert_id: int, req: AlertUpdateRequest, db: Session = Depends(get_db)):
    alert = db.query(MaintenanceAlert).filter(MaintenanceAlert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found.")
    try:
        updated = update_alert_workflow(
            db,
            alert,
            new_status=req.status,
            technician_notes=req.technician_notes,
            assigned_to=req.assigned_to,
            scheduled_for=req.scheduled_for,
            actor=req.actor,
            note=req.note,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _serialize_alert(updated, include_audit=True)


@app.get("/api/model/metrics")
def get_active_model_metrics(db: Session = Depends(get_db)):
    run = (
        db.query(ModelRun)
        .filter(ModelRun.is_active.is_(True))
        .order_by(ModelRun.trained_at.desc())
        .first()
    )
    if not run:
        metrics = pipeline.load_or_train()
        run = record_model_run(db, metrics)
    return _serialize_model_run(run)


@app.get("/api/model/runs")
def list_model_runs(db: Session = Depends(get_db)):
    runs = db.query(ModelRun).order_by(ModelRun.trained_at.desc()).limit(20).all()
    return [
        {
            "id": r.id,
            "version": r.version,
            "algorithm": r.algorithm,
            "trained_at": r.trained_at.isoformat(),
            "n_samples": r.n_samples,
            "roc_auc": r.roc_auc,
            "precision": r.precision,
            "recall": r.recall,
            "f1": r.f1,
            "accuracy": r.accuracy,
            "is_active": r.is_active,
            "notes": r.notes,
        }
        for r in runs
    ]


@app.post("/api/model/retrain")
def retrain_model(req: RetrainRequest, db: Session = Depends(get_db)):
    try:
        metrics = pipeline.train(
            algorithm=req.algorithm,
            n_samples=req.n_samples,
            seed=req.seed,
            notes=req.notes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    run = record_model_run(db, metrics)
    return _serialize_model_run(run)


@app.get("/api/model/threshold")
def get_threshold():
    return {"threshold": pipeline.get_threshold(), "model_version": pipeline.get_active_version()}


@app.patch("/api/model/threshold")
def update_threshold(req: ThresholdUpdateRequest):
    updated = pipeline.set_threshold(req.threshold)
    return {"threshold": updated, "model_version": pipeline.get_active_version()}


@app.get("/api/ingest/template")
def download_csv_template():
    rows = get_sample_csv_rows()
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=RAW_FEATURES)
    writer.writeheader()
    writer.writerows(rows)
    return Response(
        content=buf.getvalue().encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="pulseguard_sample_telemetry.csv"'},
    )


@app.post("/api/ingest/csv")
async def upload_csv(
    file: UploadFile = File(...),
    target_machine_id: int | None = Form(default=None),
    persist_readings: bool = Form(default=False),
    db: Session = Depends(get_db),
):
    if not file.filename or not file.filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are supported.")
    raw = await file.read()
    max_bytes = int(MAX_UPLOAD_MB * 1024 * 1024)
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail=f"CSV exceeds {MAX_UPLOAD_MB:.0f} MB limit.")
    try:
        return ingest_csv_batch(
            db,
            filename=file.filename,
            raw_bytes=raw,
            target_machine_id=target_machine_id,
            persist_readings=persist_readings,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/ingest/batches")
def list_upload_batches(db: Session = Depends(get_db)):
    batches = db.query(UploadBatch).order_by(UploadBatch.created_at.desc()).limit(15).all()
    return [
        {
            "id": b.id,
            "filename": b.filename,
            "machine_code": b.machine_code,
            "row_count": b.row_count,
            "valid_rows": b.valid_rows,
            "anomalies_detected": b.anomalies_detected,
            "critical_count": b.critical_count,
            "watch_count": b.watch_count,
            "avg_health_score": b.avg_health_score,
            "created_at": b.created_at.isoformat(),
        }
        for b in batches
    ]


@app.get("/api/exports/{target}")
def export_data(
    target: str,
    format: str = Query(default="csv"),
    db: Session = Depends(get_db),
):
    try:
        content, media_type, filename = build_export(db, target=target, fmt=format)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
