# PulseGuard PdM

> **Live Demo:** [pulseguard-pdm.netlify.app](https://pulseguard-pdm.netlify.app) · **API:** [pulseguard-pdm-api-production.up.railway.app](https://pulseguard-pdm-api-production.up.railway.app) · **Swagger Docs:** [/docs](https://pulseguard-pdm-api-production.up.railway.app/docs)
>
> *Live dual-model Scikit-learn workbench with interactive 7-sensor What-If Simulator, 1-click Auto Degradation Replay, Model Lab (ROC-AUC / F1 / Confusion Matrix / Retrain), and alert work-order tracking.*

Industrial **Predictive Maintenance & Dual-Model Anomaly Detection** platform built with **FastAPI**, **Scikit-learn**, **SQLAlchemy**, and **React + TypeScript + Recharts**.

> **Zero paid APIs or external keys required.** Trains, evaluates, versions, and serves real Scikit-learn models locally in seconds via Joblib.

## Key Capabilities

### 1. Multi-Machine Telemetry Fleet & CSV Ingestion
- Pre-seeded fleet of **7 realistic industrial machines** (`CNC Mill`, `Hydraulic Press`, `Air Compressor`, `Centrifugal Pump`, `Induction Motor`, `Conveyor Drive`, `Injection Molder`) with 48 hourly readings per asset.
- 7 monitored sensors: Air Temp (`°C`), Process Temp (`°C`), Rotational Speed (`RPM`), Torque (`Nm`), Vibration (`mm/s`), Tool Wear (`min`), Pressure (`bar`).
- Custom **CSV batch upload** with column alias matching (including optional Kelvin-to-Celsius conversion), row-level validation, downloadable sample template, and automatic dual-model scoring.

### 2. Real Dual-Model ML Pipeline
- **Supervised Failure Classifier** (`RandomForestClassifier` or `GradientBoostingClassifier`) predicting failure probability (`0–100%`).
- **Multi-Class Failure Mode Classifier** identifying `Thermal Dissipation`, `Overstrain`, `Power Failure`, `Tool Wear`, or `Bearing/Vibration` with probability breakdown.
- **Unsupervised Anomaly Detector** (`IsolationForest` fit exclusively on healthy operating samples) flagging novel anomalies before fixed thresholds trip.
- **Composite Equipment Health Score (0–100)**:
  `health = clamp(100 - (60 * failure_prob + 25 * anomaly_score + 15 * drift_score), 0, 100)`
  → `HEALTHY` (75–100) · `WATCH` (50–74) · `CRITICAL` (< 50).
- **Top Sensor Drivers ("Why it's failing")**: per-prediction z-score deviation vs. machine baseline weighted by learned feature importance, paired with recommended maintenance actions.

### 3. Live "What-If" Diagnostics & Degradation Replay
- Interactive 7-sensor sliders with instant debounced ML inference, scenario presets, radial health gauge, mode breakdown, and 1-click "Log to Machine".
- **1-click Degradation Replay**: step any asset forward manually or run **Auto Degradation Replay** to watch health drop, anomaly dots appear on time-series charts, and a `CRITICAL` alert trigger automatically.

### 4. Model Lab & Transparency
- Real held-out train/test evaluation: **ROC-AUC**, **Precision**, **Recall**, **F1**, **Accuracy**, **ROC curve**, and **Confusion Matrix**.
- **Adjustable Alert Probability Threshold slider** visualizing the precision/recall tradeoff live and applying thresholds globally.
- **Feature Importance** chart covering all 13 features (7 raw + 6 physics-engineered).
- **1-click Retrain** endpoint supporting `RandomForestClassifier` and `GradientBoostingClassifier` with versioned Joblib persistence and model run history.

### 5. Maintenance Alerts & Work-Order Tracking
- Prioritized alert queue (`CRITICAL` / `WARNING` / `WATCH`) with auto-deduplication per `(machine, failure_mode)`.
- Full technician workflow (`OPEN → ACKNOWLEDGED → SCHEDULED → RESOLVED`) with notes, assignee, and immutable audit log.
- Export fleet health, alerts, and readings to **CSV**, **JSON**, and styled **Excel (`.xlsx`)**.

## Quick Start (Local)

### Backend
```bash
cd backend
python -m venv .venv
.\.venv\Scripts\activate      # Windows (source .venv/bin/activate on macOS/Linux)
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Vite proxies `/api/*` requests to `http://127.0.0.1:8000`.

### Tests & Build
```bash
# Backend
cd backend && python -m pytest

# Frontend
cd frontend && npm test && npm run build
```

## Docker
```bash
docker compose up --build
```

## Deployment ($0 Idle)
- **Backend (Railway)**: Uses `backend/Dockerfile` + `backend/railway.json` with `sleepApplication: true` and `/api/health` check.
- **Frontend (Netlify)**: Uses `netlify.toml` (`base = "frontend"`, `publish = "dist"`). Set `VITE_API_BASE_URL` to your Railway backend URL.
