import { useEffect, useState } from 'react';
import { CheckCircle2, Save, Sliders, Sparkles, Wrench } from 'lucide-react';
import { api } from '../api/client';
import { DriversList } from '../components/DriversList';
import { HealthGauge } from '../components/HealthGauge';
import { StatusBadge } from '../components/StatusBadge';
import type { Machine, PredictResponse, SensorPayload } from '../types/api';

interface WhatIfPageProps {
  machines: Machine[];
  onDataChanged: () => void;
}

const SLIDERS: Array<{ key: keyof SensorPayload; label: string; unit: string; min: number; max: number; step: number }> = [
  { key: 'air_temp_c', label: 'Air Temperature', unit: '°C', min: 18, max: 42, step: 0.1 },
  { key: 'process_temp_c', label: 'Process Temperature', unit: '°C', min: 28, max: 52, step: 0.1 },
  { key: 'rpm', label: 'Rotational Speed', unit: 'RPM', min: 950, max: 2800, step: 10 },
  { key: 'torque_nm', label: 'Torque', unit: 'Nm', min: 12, max: 95, step: 0.5 },
  { key: 'vibration_mms', label: 'Vibration (RMS)', unit: 'mm/s', min: 0.5, max: 14, step: 0.1 },
  { key: 'tool_wear_min', label: 'Tool Wear', unit: 'min', min: 0, max: 280, step: 1 },
  { key: 'pressure_bar', label: 'Operating Pressure', unit: 'bar', min: 2, max: 14, step: 0.1 },
];

const PRESETS: Array<{ label: string; values: SensorPayload }> = [
  {
    label: 'Healthy Nominal',
    values: { air_temp_c: 25.8, process_temp_c: 36.4, rpm: 1550, torque_nm: 38.0, vibration_mms: 2.3, tool_wear_min: 62, pressure_bar: 6.2 },
  },
  {
    label: 'Thermal Runaway',
    values: { air_temp_c: 35.4, process_temp_c: 41.6, rpm: 1230, torque_nm: 51.0, vibration_mms: 4.8, tool_wear_min: 112, pressure_bar: 7.3 },
  },
  {
    label: 'Bearing Failure',
    values: { air_temp_c: 27.6, process_temp_c: 40.5, rpm: 1490, torque_nm: 56.5, vibration_mms: 10.4, tool_wear_min: 130, pressure_bar: 9.7 },
  },
  {
    label: 'Overstrain + Tool EOL',
    values: { air_temp_c: 27.2, process_temp_c: 38.1, rpm: 1190, torque_nm: 72.5, vibration_mms: 6.1, tool_wear_min: 234, pressure_bar: 9.8 },
  },
  {
    label: 'Power Fault',
    values: { air_temp_c: 26.2, process_temp_c: 36.8, rpm: 2450, torque_nm: 70.0, vibration_mms: 5.2, tool_wear_min: 88, pressure_bar: 10.6 },
  },
];

export function WhatIfPage({ machines, onDataChanged }: WhatIfPageProps) {
  const [sensors, setSensors] = useState<SensorPayload>(PRESETS[0].values);
  const [targetMachineId, setTargetMachineId] = useState<number>(machines[0]?.id ?? 0);
  const [prediction, setPrediction] = useState<PredictResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!targetMachineId && machines.length > 0) setTargetMachineId(machines[0].id);
  }, [machines, targetMachineId]);

  useEffect(() => {
    const timer = window.setTimeout(async () => {
      setLoading(true);
      setError(null);
      try {
        const res = await api.predictWhatIf({
          ...sensors,
          machine_id: targetMachineId || null,
        });
        setPrediction(res);
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Prediction failed.');
      } finally {
        setLoading(false);
      }
    }, 110);
    return () => window.clearTimeout(timer);
  }, [sensors, targetMachineId]);

  const handleLogReading = async () => {
    if (!targetMachineId) return;
    setSaving(true);
    setSavedMsg(null);
    setError(null);
    try {
      const res = await api.ingestReading(targetMachineId, sensors);
      const alertInfo = res.alert_triggered ? ` · Alert triggered: ${res.alert_triggered.severity}` : '';
      setSavedMsg(`Reading logged to ${res.machine.code} (Health ${res.machine.health_score.toFixed(1)})${alertInfo}`);
      onDataChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to log reading.');
    } finally {
      setSaving(false);
    }
  };

  const tempDelta = sensors.process_temp_c - sensors.air_temp_c;
  const powerKw = (sensors.torque_nm * sensors.rpm * 2 * Math.PI) / 60000;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Preset bar */}
      <div className="panel" style={{ padding: '14px 18px' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 10 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <span style={{ fontSize: 12, color: 'var(--text-secondary)', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 5 }}>
              <Sparkles size={13} color="#06b6d4" /> SCENARIOS
            </span>
            {PRESETS.map((p) => (
              <button key={p.label} className="btn btn-sm" onClick={() => setSensors(p.values)}>
                {p.label}
              </button>
            ))}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <select
              className="select"
              value={targetMachineId}
              onChange={(e) => setTargetMachineId(Number(e.target.value))}
            >
              {machines.map((m) => (
                <option key={m.id} value={m.id}>{m.code} Baseline</option>
              ))}
            </select>
            <button className="btn btn-primary btn-sm" disabled={saving || !targetMachineId} onClick={handleLogReading}>
              <Save size={13} /> {saving ? 'Saving...' : 'Log to Machine'}
            </button>
          </div>
        </div>
      </div>

      {savedMsg && (
        <div className="banner banner-success">
          <CheckCircle2 size={15} /> <span>{savedMsg}</span>
        </div>
      )}
      {error && <div className="banner banner-error">{error}</div>}

      <div className="grid-whatif">
        {/* Sliders panel */}
        <div className="panel">
          <div className="panel-header">
            <div>
              <div className="panel-title" style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <Sliders size={15} color="#06b6d4" /> Live Sensor Controls
              </div>
              <div className="panel-sub">Drag any slider to run instant dual-model inference</div>
            </div>
          </div>

          <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
            {SLIDERS.map((s) => (
              <div key={s.key} className="slider-row">
                <div className="slider-head">
                  <span style={{ fontWeight: 500 }}>{s.label}</span>
                  <span className="mono" style={{ fontWeight: 700, color: '#67e8f9' }}>
                    {sensors[s.key].toFixed(s.step < 1 ? 1 : 0)} <span style={{ color: 'var(--text-muted)', fontWeight: 500 }}>{s.unit}</span>
                  </span>
                </div>
                <input
                  type="range"
                  min={s.min}
                  max={s.max}
                  step={s.step}
                  value={sensors[s.key]}
                  onChange={(e) => setSensors((prev) => ({ ...prev, [s.key]: parseFloat(e.target.value) }))}
                />
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10.5, color: 'var(--text-muted)' }}>
                  <span>{s.min} {s.unit}</span>
                  <span>{s.max} {s.unit}</span>
                </div>
              </div>
            ))}
          </div>

          {/* Engineered physics metrics preview */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 10, marginTop: 14 }}>
            <div style={{ padding: '10px 12px', background: 'rgba(10,18,33,0.75)', borderRadius: 9, border: '1px solid var(--border)' }}>
              <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Derived Temp Delta (ΔT)</div>
              <div className="mono" style={{ fontSize: 16, fontWeight: 700, color: tempDelta < 8.5 ? '#fda4af' : '#6ee7b7' }}>
                {tempDelta.toFixed(1)} °C
              </div>
            </div>
            <div style={{ padding: '10px 12px', background: 'rgba(10,18,33,0.75)', borderRadius: 9, border: '1px solid var(--border)' }}>
              <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Derived Mechanical Power</div>
              <div className="mono" style={{ fontSize: 16, fontWeight: 700, color: powerKw > 11 || powerKw < 3 ? '#fcd34d' : '#f1f5f9' }}>
                {powerKw.toFixed(2)} kW
              </div>
            </div>
          </div>
        </div>

        {/* Live ML Result panel */}
        <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="panel-header" style={{ marginBottom: 0 }}>
            <div>
              <div className="panel-title">Live Dual-Model Diagnosis</div>
              <div className="panel-sub">
                {loading ? 'Scoring...' : `Model ${prediction?.model_version || '—'} · Threshold ${((prediction?.threshold_used || 0.5) * 100).toFixed(0)}%`}
              </div>
            </div>
            {prediction && <StatusBadge status={prediction.status} />}
          </div>

          {prediction && (
            <>
              <div style={{ display: 'grid', gridTemplateColumns: '190px 1fr', gap: 16, alignItems: 'center', background: 'rgba(10,18,33,0.55)', padding: 14, borderRadius: 12, border: '1px solid var(--border)' }}>
                <HealthGauge score={prediction.health_score} status={prediction.status} size={178} />
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  <div>
                    <div style={{ fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase' }}>Predicted Failure Mode</div>
                    <div style={{ fontSize: 20, fontWeight: 700, color: prediction.predicted_failure_mode === 'Healthy' ? '#6ee7b7' : '#fcd34d' }}>
                      {prediction.predicted_failure_mode}
                    </div>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8 }}>
                    <div>
                      <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Failure Prob</div>
                      <div className="mono" style={{ fontSize: 18, fontWeight: 700 }}>{prediction.failure_probability_pct.toFixed(1)}%</div>
                    </div>
                    <div>
                      <div style={{ fontSize: 11, color: 'var(--text-muted)' }}>Anomaly Flag</div>
                      <div style={{ marginTop: 2 }}>
                        <span className={`badge ${prediction.is_anomaly ? 'badge-critical' : 'badge-healthy'}`}>
                          {prediction.is_anomaly ? `ANOMALY (${prediction.anomaly_score.toFixed(2)})` : `NORMAL (${prediction.anomaly_score.toFixed(2)})`}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Action Recommendation */}
              <div style={{ display: 'flex', gap: 9, alignItems: 'flex-start', padding: '11px 13px', borderRadius: 10, background: 'rgba(6,182,212,0.08)', border: '1px solid rgba(6,182,212,0.25)', fontSize: 12.5 }}>
                <Wrench size={15} color="#38bdf8" style={{ flexShrink: 0, marginTop: 2 }} />
                <div>
                  <strong style={{ color: '#bae6fd' }}>Recommended Action: </strong>
                  {prediction.recommended_action}
                </div>
              </div>

              {/* Failure Mode Probability Breakdown */}
              <div>
                <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)', marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  Failure Mode Probability Breakdown
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
                  {prediction.mode_breakdown.map((mb) => (
                    <div key={mb.mode} style={{ display: 'grid', gridTemplateColumns: '148px 1fr 48px', alignItems: 'center', gap: 10, fontSize: 12 }}>
                      <span style={{ color: mb.mode === 'Healthy' ? '#6ee7b7' : 'var(--text-primary)' }}>{mb.mode}</span>
                      <div className="health-bar-track" style={{ height: 6 }}>
                        <div
                          className="health-bar-fill"
                          style={{
                            width: `${mb.probability}%`,
                            background: mb.mode === 'Healthy' ? '#10b981' : '#f59e0b',
                          }}
                        />
                      </div>
                      <span className="mono" style={{ textAlign: 'right', color: 'var(--text-secondary)' }}>{mb.probability.toFixed(1)}%</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Top drivers */}
              <div>
                <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)', marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                  Top Sensor Drivers vs. Baseline
                </div>
                <DriversList drivers={prediction.top_drivers} compact />
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
