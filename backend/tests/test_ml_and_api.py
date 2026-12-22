from __future__ import annotations

import io
import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Point DB & models to an isolated temp directory for tests
_TMP_DIR = Path(tempfile.mkdtemp(prefix="pulseguard_test_"))
os.environ["APP_DATA_DIR"] = str(_TMP_DIR)
os.environ["MODEL_DIR"] = str(_TMP_DIR / "models")
os.environ["DATABASE_URL"] = f"sqlite:///{(_TMP_DIR / 'test.db').as_posix()}"
os.environ["DEMO_SEED_ON_STARTUP"] = "true"

from app.main import app  # noqa: E402
from app.ml.pipeline import pipeline  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_health_endpoint(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["model_loaded"] is True
    assert body["model_version"] != "untrained"


def test_fleet_summary_and_seeded_machines(client: TestClient):
    res = client.get("/api/fleet/summary")
    assert res.status_code == 200
    data = res.json()
    assert data["kpis"]["total_machines"] == 7
    assert data["kpis"]["total_readings"] == 7 * 48
    assert len(data["machines"]) == 7
    assert len(data["fleet_trend"]) >= 12
    # Should have a realistic mix of healthy and degraded machines
    statuses = {m["status"] for m in data["machines"]}
    assert "HEALTHY" in statuses
    assert ("CRITICAL" in statuses) or ("WATCH" in statuses)


def test_dual_model_metrics_and_threshold_sweep(client: TestClient):
    res = client.get("/api/model/metrics")
    assert res.status_code == 200
    m = res.json()
    assert m["roc_auc"] >= 0.88
    assert 0.0 <= m["precision"] <= 1.0
    assert 0.0 <= m["recall"] <= 1.0
    assert 0.0 <= m["f1"] <= 1.0
    cm = m["confusion_matrix"]
    assert cm["tn"] + cm["fp"] + cm["fn"] + cm["tp"] == m["n_test"]
    assert len(m["threshold_metrics"]) >= 15
    assert len(m["feature_importance"]) == 13
    assert len(m["failure_mode_metrics"]) >= 5
    iso = m["isolation_stats"]
    assert iso["failure_mean_score"] > iso["healthy_mean_score"]


def test_what_if_predict_healthy_vs_critical(client: TestClient):
    healthy = client.post(
        "/api/predict",
        json={
            "air_temp_c": 25.5,
            "process_temp_c": 36.2,
            "rpm": 1550,
            "torque_nm": 37.5,
            "vibration_mms": 2.2,
            "tool_wear_min": 55,
            "pressure_bar": 6.1,
        },
    )
    assert healthy.status_code == 200
    hp = healthy.json()
    assert hp["status"] == "HEALTHY"
    assert hp["health_score"] >= 75.0
    assert len(hp["top_drivers"]) >= 3

    critical = client.post(
        "/api/predict",
        json={
            "air_temp_c": 35.0,
            "process_temp_c": 41.2,
            "rpm": 1220,
            "torque_nm": 70.0,
            "vibration_mms": 10.2,
            "tool_wear_min": 235,
            "pressure_bar": 10.1,
        },
    )
    assert critical.status_code == 200
    cp = critical.json()
    assert cp["status"] == "CRITICAL"
    assert cp["health_score"] < 50.0
    assert cp["is_anomaly"] is True
    assert cp["predicted_failure_mode"] != "Healthy"


def test_degradation_replay_triggers_alert_and_reset(client: TestClient):
    machines = client.get("/api/machines").json()
    healthy_machine = next(m for m in machines if m["code"] == "CNC-01")
    initial_health = healthy_machine["health_score"]

    # Step forward 6 steps twice -> should degrade dramatically
    r1 = client.post(f"/api/machines/{healthy_machine['id']}/simulate-step?steps=6")
    assert r1.status_code == 200
    r2 = client.post(f"/api/machines/{healthy_machine['id']}/simulate-step?steps=5")
    assert r2.status_code == 200
    degraded_health = r2.json()["machine"]["health_score"]
    assert degraded_health < initial_health
    assert degraded_health < 75.0
    assert r2.json()["alert_triggered"] is not None

    # Reset back to nominal baseline
    rr = client.post(f"/api/machines/{healthy_machine['id']}/reset-degradation")
    assert rr.status_code == 200
    assert rr.json()["machine"]["degradation_step"] == 0
    assert rr.json()["machine"]["health_score"] >= 75.0


def test_alert_workflow_and_audit_log(client: TestClient):
    alerts = client.get("/api/alerts").json()["alerts"]
    assert len(alerts) >= 1
    aid = alerts[0]["id"]

    p1 = client.patch(
        f"/api/alerts/{aid}",
        json={"status": "ACKNOWLEDGED", "assigned_to": "R. Patel", "technician_notes": "Inspecting bearing housing"},
    )
    assert p1.status_code == 200
    assert p1.json()["status"] == "ACKNOWLEDGED"
    assert len(p1.json()["audit_logs"]) >= 2

    p2 = client.patch(f"/api/alerts/{aid}", json={"status": "SCHEDULED", "note": "Scheduled for night shift"})
    assert p2.status_code == 200
    assert p2.json()["status"] == "SCHEDULED"

    p3 = client.patch(f"/api/alerts/{aid}", json={"status": "RESOLVED", "technician_notes": "Replaced faulty bearing"})
    assert p3.status_code == 200
    assert p3.json()["status"] == "RESOLVED"
    assert p3.json()["resolved_at"] is not None


def test_csv_template_and_batch_scoring(client: TestClient):
    tmpl = client.get("/api/ingest/template")
    assert tmpl.status_code == 200
    assert "vibration_mms" in tmpl.text

    upload = client.post(
        "/api/ingest/csv",
        files={"file": ("sample.csv", io.BytesIO(tmpl.content), "text/csv")},
        data={"persist_readings": "false"},
    )
    assert upload.status_code == 200
    body = upload.json()
    assert body["summary"]["valid_rows"] == 7
    assert body["summary"]["anomalies_detected"] >= 1
    assert len(body["results"]) == 7

    # Invalid CSV missing required columns returns 400
    bad = client.post(
        "/api/ingest/csv",
        files={"file": ("bad.csv", io.BytesIO(b"foo,bar\n1,2\n"), "text/csv")},
    )
    assert bad.status_code == 400


def test_exports_csv_json_xlsx(client: TestClient):
    for target in ("fleet", "alerts"):
        for fmt in ("csv", "json", "xlsx"):
            res = client.get(f"/api/exports/{target}?format={fmt}")
            assert res.status_code == 200
            assert len(res.content) > 50


def test_threshold_update_and_retrain(client: TestClient):
    tr = client.patch("/api/model/threshold", json={"threshold": 0.40})
    assert tr.status_code == 200
    assert tr.json()["threshold"] == 0.40
    assert pipeline.get_threshold() == 0.40

    rt = client.post(
        "/api/model/retrain",
        json={"algorithm": "gradient_boosting", "n_samples": 1600, "seed": 99, "notes": "Pytest GB check"},
    )
    assert rt.status_code == 200
    body = rt.json()
    assert body["algorithm"] == "GradientBoostingClassifier"
    assert body["roc_auc"] >= 0.85

    runs = client.get("/api/model/runs").json()
    assert len(runs) >= 2
