from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from sqlalchemy.orm import Session

from app.models import Machine, MaintenanceAlert, SensorReading


def _fleet_rows(db: Session) -> list[dict]:
    machines = db.query(Machine).order_by(Machine.health_score.asc()).all()
    rows = []
    for m in machines:
        drivers = json.loads(m.top_drivers_json or "[]")
        rows.append(
            {
                "Code": m.code,
                "Machine Name": m.name,
                "Type": m.machine_type,
                "Location": m.location,
                "Status": m.status,
                "Health Score": round(m.health_score, 1),
                "Failure Prob (%)": round(m.failure_probability * 100, 1),
                "Anomaly Score": round(m.anomaly_score, 3),
                "Is Anomaly": "Yes" if m.is_anomaly else "No",
                "Likely Failure Mode": m.likely_failure_mode,
                "Top Driver": drivers[0]["summary"] if drivers else "—",
                "Recommended Action": m.recommended_action,
                "Last Reading (UTC)": m.last_reading_at.strftime("%Y-%m-%d %H:%M") if m.last_reading_at else "—",
            }
        )
    return rows


def _alert_rows(db: Session) -> list[dict]:
    alerts = (
        db.query(MaintenanceAlert, Machine)
        .join(Machine, MaintenanceAlert.machine_id == Machine.id)
        .order_by(MaintenanceAlert.updated_at.desc())
        .all()
    )
    rows = []
    for a, m in alerts:
        drivers = json.loads(a.top_drivers_json or "[]")
        rows.append(
            {
                "Alert ID": a.id,
                "Machine Code": m.code,
                "Machine Name": m.name,
                "Severity": a.severity,
                "Status": a.status,
                "Failure Mode": a.failure_mode,
                "Trigger Source": a.trigger_source,
                "Health Score": round(a.health_score, 1),
                "Failure Prob (%)": round(a.failure_probability * 100, 1),
                "Anomaly Score": round(a.anomaly_score, 3),
                "Occurrences": a.occurrence_count,
                "Assigned To": a.assigned_to or "Unassigned",
                "Top Driver": drivers[0]["summary"] if drivers else "—",
                "Technician Notes": a.technician_notes or "",
                "Updated (UTC)": a.updated_at.strftime("%Y-%m-%d %H:%M") if a.updated_at else "—",
            }
        )
    return rows


def _reading_rows(db: Session, limit: int = 400) -> list[dict]:
    items = (
        db.query(SensorReading, Machine)
        .join(Machine, SensorReading.machine_id == Machine.id)
        .order_by(SensorReading.recorded_at.desc())
        .limit(limit)
        .all()
    )
    rows = []
    for r, m in items:
        rows.append(
            {
                "Machine Code": m.code,
                "Recorded (UTC)": r.recorded_at.strftime("%Y-%m-%d %H:%M"),
                "Air Temp (C)": r.air_temp_c,
                "Process Temp (C)": r.process_temp_c,
                "RPM": r.rpm,
                "Torque (Nm)": r.torque_nm,
                "Vibration (mm/s)": r.vibration_mms,
                "Tool Wear (min)": r.tool_wear_min,
                "Pressure (bar)": r.pressure_bar,
                "Health Score": r.health_score,
                "Failure Prob (%)": round(r.failure_probability * 100, 1),
                "Anomaly Score": round(r.anomaly_score, 3),
                "Is Anomaly": "Yes" if r.is_anomaly else "No",
                "Status": r.status,
                "Failure Mode": r.predicted_failure_mode,
                "Source": r.source,
            }
        )
    return rows


def _to_csv_bytes(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    if not rows:
        return b""
    writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _write_styled_sheet(ws, title: str, rows: list[dict]) -> None:
    header_fill = PatternFill(start_color="0F172A", end_color="0F172A", fill_type="solid")
    header_font = Font(color="F8FAFC", bold=True, size=10)
    title_font = Font(color="0F172A", bold=True, size=13)

    ws.title = title
    ws["A1"] = f"PulseGuard PdM — {title}"
    ws["A1"].font = title_font
    ws["A2"] = f"Generated {datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}"
    ws["A2"].font = Font(color="64748B", italic=True, size=9)

    if not rows:
        ws["A4"] = "No records found."
        return

    headers = list(rows[0].keys())
    for c_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=c_idx, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")

    for r_idx, row in enumerate(rows, start=5):
        for c_idx, h in enumerate(headers, start=1):
            ws.cell(row=r_idx, column=c_idx, value=row[h])

    for c_idx, h in enumerate(headers, start=1):
        max_len = max([len(str(h))] + [len(str(r[h])) for r in rows[:100]])
        ws.column_dimensions[get_column_letter(c_idx)].width = min(max(max_len + 3, 12), 46)

    ws.freeze_panes = "A5"


def build_export(db: Session, target: str, fmt: str) -> tuple[bytes, str, str]:
    target = target.lower()
    fmt = fmt.lower()
    if target not in {"fleet", "alerts", "readings"}:
        raise ValueError("Target must be one of: fleet, alerts, readings")
    if fmt not in {"csv", "json", "xlsx"}:
        raise ValueError("Format must be one of: csv, json, xlsx")

    fleet = _fleet_rows(db)
    alerts = _alert_rows(db)
    readings = _reading_rows(db)

    dataset_map = {"fleet": fleet, "alerts": alerts, "readings": readings}
    rows = dataset_map[target]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M")

    if fmt == "csv":
        return _to_csv_bytes(rows), "text/csv; charset=utf-8", f"pulseguard_{target}_{stamp}.csv"

    if fmt == "json":
        payload = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "target": target,
            "count": len(rows),
            "data": rows,
        }
        return json.dumps(payload, indent=2).encode("utf-8"), "application/json", f"pulseguard_{target}_{stamp}.json"

    wb = Workbook()
    ws0 = wb.active
    if target == "fleet":
        _write_styled_sheet(ws0, "Fleet Health", fleet)
        _write_styled_sheet(wb.create_sheet(), "Alerts", alerts)
    elif target == "alerts":
        _write_styled_sheet(ws0, "Alerts", alerts)
        _write_styled_sheet(wb.create_sheet(), "Fleet Health", fleet)
    else:
        _write_styled_sheet(ws0, "Sensor Readings", readings)
        _write_styled_sheet(wb.create_sheet(), "Fleet Health", fleet)

    out = io.BytesIO()
    wb.save(out)
    return (
        out.getvalue(),
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        f"pulseguard_{target}_{stamp}.xlsx",
    )
