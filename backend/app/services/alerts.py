from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import AlertAuditLog, Machine, MaintenanceAlert, SensorReading

VALID_TRANSITIONS: dict[str, set[str]] = {
    "OPEN": {"ACKNOWLEDGED", "SCHEDULED", "RESOLVED"},
    "ACKNOWLEDGED": {"SCHEDULED", "RESOLVED", "OPEN"},
    "SCHEDULED": {"RESOLVED", "ACKNOWLEDGED", "OPEN"},
    "RESOLVED": {"OPEN"},
}


def evaluate_and_create_alert(
    db: Session,
    machine: Machine,
    reading: SensorReading,
    prediction: dict,
    threshold: float,
) -> MaintenanceAlert | None:
    """Create or deduplicate an alert when a reading breaches failure/anomaly/health criteria."""
    health = float(prediction["health_score"])
    fail_prob = float(prediction["failure_probability"])
    is_anomaly = bool(prediction["is_anomaly"])
    mode = str(prediction["predicted_failure_mode"])

    should_fail = fail_prob >= threshold
    if health < 50.0 or (should_fail and is_anomaly):
        severity = "CRITICAL"
    elif health < 75.0 or should_fail:
        severity = "WARNING" if fail_prob >= threshold * 0.85 else "WATCH"
    elif is_anomaly:
        severity = "WATCH"
    else:
        return None

    if should_fail and is_anomaly:
        trigger_source = "dual"
    elif should_fail:
        trigger_source = "failure_model"
    elif is_anomaly:
        trigger_source = "anomaly_model"
    else:
        trigger_source = "health_drift"

    alert_mode = mode if mode != "Healthy" else machine.target_failure_mode
    dedup_key = f"{machine.code}:{alert_mode}"

    existing = (
        db.query(MaintenanceAlert)
        .filter(
            MaintenanceAlert.machine_id == machine.id,
            MaintenanceAlert.dedup_key == dedup_key,
            MaintenanceAlert.status.in_(["OPEN", "ACKNOWLEDGED", "SCHEDULED"]),
        )
        .order_by(MaintenanceAlert.created_at.desc())
        .first()
    )

    drivers = prediction.get("top_drivers", [])
    top_driver_text = drivers[0]["summary"] if drivers else "Sensor drift detected"
    severity_rank = {"WATCH": 1, "WARNING": 2, "CRITICAL": 3}

    if existing:
        existing.occurrence_count += 1
        existing.reading_id = reading.id
        existing.health_score = health
        existing.failure_probability = fail_prob
        existing.anomaly_score = float(prediction["anomaly_score"])
        existing.top_drivers_json = json.dumps(drivers)
        existing.recommended_action = prediction["recommended_action"]
        existing.updated_at = datetime.now(timezone.utc)
        if severity_rank.get(severity, 0) > severity_rank.get(existing.severity, 0):
            old_sev = existing.severity
            existing.severity = severity
            existing.title = f"{alert_mode} risk escalated on {machine.code}"
            existing.message = (
                f"{machine.name} escalated from {old_sev} to {severity}. "
                f"Health {health:.1f}/100, failure risk {fail_prob*100:.1f}%. {top_driver_text}."
            )
            db.add(
                AlertAuditLog(
                    alert_id=existing.id,
                    from_status=existing.status,
                    to_status=existing.status,
                    note=f"Severity escalated {old_sev} -> {severity} (Health {health:.1f})",
                    actor="PulseGuard Engine",
                )
            )
        return existing

    title = f"{alert_mode} detected on {machine.code}"
    message = (
        f"{machine.name} health dropped to {health:.1f}/100 "
        f"(failure probability {fail_prob*100:.1f}%, anomaly score {prediction['anomaly_score']:.2f}). "
        f"Primary driver: {top_driver_text}."
    )
    alert = MaintenanceAlert(
        machine_id=machine.id,
        reading_id=reading.id,
        severity=severity,
        title=title,
        failure_mode=alert_mode,
        message=message,
        trigger_source=trigger_source,
        health_score=health,
        failure_probability=fail_prob,
        anomaly_score=float(prediction["anomaly_score"]),
        top_drivers_json=json.dumps(drivers),
        recommended_action=prediction["recommended_action"],
        status="OPEN",
        dedup_key=dedup_key,
        occurrence_count=1,
    )
    db.add(alert)
    db.flush()
    db.add(
        AlertAuditLog(
            alert_id=alert.id,
            from_status=None,
            to_status="OPEN",
            note=f"Auto-triggered by {trigger_source} ({severity}) — {top_driver_text}",
            actor="PulseGuard Engine",
        )
    )
    return alert


def update_alert_workflow(
    db: Session,
    alert: MaintenanceAlert,
    new_status: str | None = None,
    technician_notes: str | None = None,
    assigned_to: str | None = None,
    scheduled_for: datetime | None = None,
    actor: str = "Maintenance Lead",
    note: str | None = None,
) -> MaintenanceAlert:
    old_status = alert.status
    audit_parts: list[str] = []

    if new_status and new_status != old_status:
        allowed = VALID_TRANSITIONS.get(old_status, set())
        if new_status not in allowed:
            raise ValueError(f"Invalid transition from {old_status} to {new_status}. Allowed: {sorted(allowed)}")
        alert.status = new_status
        audit_parts.append(f"Status {old_status} -> {new_status}")
        if new_status == "RESOLVED":
            alert.resolved_at = datetime.now(timezone.utc)
        elif old_status == "RESOLVED":
            alert.resolved_at = None

    if technician_notes is not None and technician_notes != alert.technician_notes:
        alert.technician_notes = technician_notes
        audit_parts.append("Technician notes updated")

    if assigned_to is not None and assigned_to != alert.assigned_to:
        alert.assigned_to = assigned_to
        audit_parts.append(f"Assigned to {assigned_to or 'unassigned'}")

    if scheduled_for is not None:
        alert.scheduled_for = scheduled_for
        audit_parts.append(f"Scheduled for {scheduled_for.strftime('%Y-%m-%d %H:%M UTC')}")

    alert.updated_at = datetime.now(timezone.utc)

    if audit_parts or note:
        db.add(
            AlertAuditLog(
                alert_id=alert.id,
                from_status=old_status,
                to_status=alert.status,
                note=note or " · ".join(audit_parts),
                actor=actor,
            )
        )
    db.commit()
    db.refresh(alert)
    return alert
