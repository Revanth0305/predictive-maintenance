from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Machine(Base):
    __tablename__ = "machines"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    machine_type: Mapped[str] = mapped_column(String(64), nullable=False)
    location: Mapped[str] = mapped_column(String(120), nullable=False)
    manufacturer: Mapped[str] = mapped_column(String(100), default="Industrial Systems")
    installed_year: Mapped[int] = mapped_column(Integer, default=2021)
    baseline_json: Mapped[str] = mapped_column(Text, default="{}")
    nominal_json: Mapped[str] = mapped_column(Text, default="{}")
    target_failure_mode: Mapped[str] = mapped_column(String(64), default="Bearing/Vibration")
    status: Mapped[str] = mapped_column(String(24), default="HEALTHY", index=True)
    health_score: Mapped[float] = mapped_column(Float, default=92.0)
    failure_probability: Mapped[float] = mapped_column(Float, default=0.05)
    anomaly_score: Mapped[float] = mapped_column(Float, default=0.1)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False)
    likely_failure_mode: Mapped[str] = mapped_column(String(64), default="Healthy")
    top_drivers_json: Mapped[str] = mapped_column(Text, default="[]")
    recommended_action: Mapped[str] = mapped_column(Text, default="Continue routine condition monitoring.")
    degradation_step: Mapped[int] = mapped_column(Integer, default=0)
    last_reading_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    readings: Mapped[list["SensorReading"]] = relationship(
        "SensorReading", back_populates="machine", cascade="all, delete-orphan"
    )
    alerts: Mapped[list["MaintenanceAlert"]] = relationship(
        "MaintenanceAlert", back_populates="machine", cascade="all, delete-orphan"
    )


class SensorReading(Base):
    __tablename__ = "sensor_readings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id", ondelete="CASCADE"), index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, default=utcnow)

    air_temp_c: Mapped[float] = mapped_column(Float, nullable=False)
    process_temp_c: Mapped[float] = mapped_column(Float, nullable=False)
    rpm: Mapped[float] = mapped_column(Float, nullable=False)
    torque_nm: Mapped[float] = mapped_column(Float, nullable=False)
    vibration_mms: Mapped[float] = mapped_column(Float, nullable=False)
    tool_wear_min: Mapped[float] = mapped_column(Float, nullable=False)
    pressure_bar: Mapped[float] = mapped_column(Float, nullable=False)

    temp_delta_c: Mapped[float] = mapped_column(Float, default=0.0)
    mechanical_power_kw: Mapped[float] = mapped_column(Float, default=0.0)

    failure_probability: Mapped[float] = mapped_column(Float, default=0.0)
    anomaly_score: Mapped[float] = mapped_column(Float, default=0.0)
    is_anomaly: Mapped[bool] = mapped_column(Boolean, default=False)
    drift_score: Mapped[float] = mapped_column(Float, default=0.0)
    health_score: Mapped[float] = mapped_column(Float, default=100.0)
    status: Mapped[str] = mapped_column(String(24), default="HEALTHY")
    predicted_failure_mode: Mapped[str] = mapped_column(String(64), default="Healthy")
    sensor_drivers_json: Mapped[str] = mapped_column(Text, default="[]")
    source: Mapped[str] = mapped_column(String(32), default="seeded")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    machine: Mapped["Machine"] = relationship("Machine", back_populates="readings")


class MaintenanceAlert(Base):
    __tablename__ = "maintenance_alerts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    machine_id: Mapped[int] = mapped_column(ForeignKey("machines.id", ondelete="CASCADE"), index=True)
    reading_id: Mapped[int | None] = mapped_column(
        ForeignKey("sensor_readings.id", ondelete="SET NULL"), nullable=True
    )
    severity: Mapped[str] = mapped_column(String(24), index=True)  # CRITICAL, WARNING, WATCH
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    failure_mode: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    trigger_source: Mapped[str] = mapped_column(String(32), default="dual")  # failure_model, anomaly_model, dual
    health_score: Mapped[float] = mapped_column(Float, default=0.0)
    failure_probability: Mapped[float] = mapped_column(Float, default=0.0)
    anomaly_score: Mapped[float] = mapped_column(Float, default=0.0)
    top_drivers_json: Mapped[str] = mapped_column(Text, default="[]")
    recommended_action: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="OPEN", index=True)  # OPEN, ACKNOWLEDGED, SCHEDULED, RESOLVED
    technician_notes: Mapped[str] = mapped_column(Text, default="")
    assigned_to: Mapped[str] = mapped_column(String(80), default="")
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    dedup_key: Mapped[str] = mapped_column(String(120), index=True)
    occurrence_count: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    machine: Mapped["Machine"] = relationship("Machine", back_populates="alerts")
    audit_logs: Mapped[list["AlertAuditLog"]] = relationship(
        "AlertAuditLog", back_populates="alert", cascade="all, delete-orphan"
    )


class AlertAuditLog(Base):
    __tablename__ = "alert_audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    alert_id: Mapped[int] = mapped_column(ForeignKey("maintenance_alerts.id", ondelete="CASCADE"), index=True)
    from_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="")
    actor: Mapped[str] = mapped_column(String(80), default="PulseGuard Engine")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    alert: Mapped["MaintenanceAlert"] = relationship("MaintenanceAlert", back_populates="audit_logs")


class ModelRun(Base):
    __tablename__ = "model_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    version: Mapped[str] = mapped_column(String(48), unique=True, index=True)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    trained_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    n_samples: Mapped[int] = mapped_column(Integer, default=0)
    n_train: Mapped[int] = mapped_column(Integer, default=0)
    n_test: Mapped[int] = mapped_column(Integer, default=0)
    positive_rate: Mapped[float] = mapped_column(Float, default=0.0)
    default_threshold: Mapped[float] = mapped_column(Float, default=0.5)
    roc_auc: Mapped[float] = mapped_column(Float, default=0.0)
    precision: Mapped[float] = mapped_column(Float, default=0.0)
    recall: Mapped[float] = mapped_column(Float, default=0.0)
    f1: Mapped[float] = mapped_column(Float, default=0.0)
    accuracy: Mapped[float] = mapped_column(Float, default=0.0)
    confusion_matrix_json: Mapped[str] = mapped_column(Text, default="{}")
    roc_curve_json: Mapped[str] = mapped_column(Text, default="[]")
    pr_curve_json: Mapped[str] = mapped_column(Text, default="[]")
    threshold_metrics_json: Mapped[str] = mapped_column(Text, default="[]")
    feature_importance_json: Mapped[str] = mapped_column(Text, default="[]")
    failure_mode_metrics_json: Mapped[str] = mapped_column(Text, default="[]")
    isolation_stats_json: Mapped[str] = mapped_column(Text, default="{}")
    artifact_path: Mapped[str] = mapped_column(String(255), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class UploadBatch(Base):
    __tablename__ = "upload_batches"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    filename: Mapped[str] = mapped_column(String(180), nullable=False)
    machine_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    row_count: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    anomalies_detected: Mapped[int] = mapped_column(Integer, default=0)
    critical_count: Mapped[int] = mapped_column(Integer, default=0)
    watch_count: Mapped[int] = mapped_column(Integer, default=0)
    avg_health_score: Mapped[float] = mapped_column(Float, default=100.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
