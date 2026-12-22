import { useEffect, useRef, useState } from 'react';
import {
  AlertTriangle,
  FastForward,
  Pause,
  Play,
  RotateCcw,
  Wrench,
} from 'lucide-react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client';
import { DriversList } from '../components/DriversList';
import { HealthGauge } from '../components/HealthGauge';
import { StatusBadge } from '../components/StatusBadge';
import type { Machine, MachineDetailResponse, SensorReading } from '../types/api';

interface MachineDetailPageProps {
  machines: Machine[];
  selectedId: number;
  onSelectMachine: (id: number) => void;
  onDataChanged: () => void;
}

interface CustomDotProps {
  cx?: number;
  cy?: number;
  payload?: SensorReading & { label: string };
}

function AnomalyDot({ cx, cy, payload }: CustomDotProps) {
  if (!payload?.is_anomaly || cx == null || cy == null) return null;
  return (
    <circle
      cx={cx}
      cy={cy}
      r={4.5}
      fill="#f43f5e"
      stroke="#fff1f2"
      strokeWidth={1.3}
    />
  );
}

export function MachineDetailPage({
  machines,
  selectedId,
  onSelectMachine,
  onDataChanged,
}: MachineDetailPageProps) {
  const [detail, setDetail] = useState<MachineDetailResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [autoReplay, setAutoReplay] = useState(false);
  const [toast, setToast] = useState<{ type: 'info' | 'error' | 'success'; text: string } | null>(null);
  const replayTimer = useRef<number | null>(null);

  const loadDetail = async (id: number) => {
    setLoading(true);
    try {
      const res = await api.getMachineDetail(id, 80);
      setDetail(res);
    } catch (e) {
      setToast({ type: 'error', text: e instanceof Error ? e.message : 'Failed to load machine.' });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    setAutoReplay(false);
    setToast(null);
    loadDetail(selectedId);
  }, [selectedId]);

  const handleStep = async (steps = 1) => {
    if (busy) return;
    setBusy(true);
    try {
      const res = await api.simulateStep(selectedId, steps);
      if (res.alert_triggered) {
        setToast({
          type: 'error',
          text: `Auto-Alert (${res.alert_triggered.severity}): ${res.alert_triggered.title} — Health ${res.machine.health_score.toFixed(1)}`,
        });
      } else {
        setToast({
          type: 'info',
          text: `Degradation step #${res.degradation_step} applied · Health ${res.machine.health_score.toFixed(1)} · Risk ${res.machine.failure_probability_pct.toFixed(1)}%`,
        });
      }
      await loadDetail(selectedId);
      onDataChanged();
      if (res.machine.health_score < 28 && autoReplay) {
        setAutoReplay(false);
      }
    } catch (e) {
      setToast({ type: 'error', text: e instanceof Error ? e.message : 'Simulation step failed.' });
      setAutoReplay(false);
    } finally {
      setBusy(false);
    }
  };

  const handleReset = async () => {
    setAutoReplay(false);
    setBusy(true);
    try {
      await api.resetDegradation(selectedId);
      setToast({ type: 'success', text: 'Simulated degradation cleared. Asset restored to nominal baseline.' });
      await loadDetail(selectedId);
      onDataChanged();
    } catch (e) {
      setToast({ type: 'error', text: e instanceof Error ? e.message : 'Reset failed.' });
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (!autoReplay) {
      if (replayTimer.current) window.clearInterval(replayTimer.current);
      replayTimer.current = null;
      return;
    }
    replayTimer.current = window.setInterval(() => {
      handleStep(1);
    }, 1500);
    return () => {
      if (replayTimer.current) window.clearInterval(replayTimer.current);
    };
  }, [autoReplay, selectedId]);

  const machine = detail?.machine;
  const latest = detail?.latest_reading;
  const chartData = (detail?.readings || []).map((r) => ({
    ...r,
    label: new Date(r.recorded_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
  }));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Machine selector & Degradation Replay Toolbar */}
      <div className="panel" style={{ padding: '14px 18px' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
            <label style={{ fontSize: 12, color: 'var(--text-secondary)', fontWeight: 600 }}>ASSET</label>
            <select
              className="select"
              value={selectedId}
              onChange={(e) => onSelectMachine(Number(e.target.value))}
              style={{ minWidth: 260 }}
            >
              {machines.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.code} — {m.name} ({m.status})
                </option>
              ))}
            </select>
            {machine && <StatusBadge status={machine.status} />}
            {machine && machine.degradation_step > 0 && (
              <span className="badge badge-info mono">REPLAY STEP #{machine.degradation_step}</span>
            )}
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <button className="btn btn-primary btn-sm" onClick={() => setAutoReplay((v) => !v)} disabled={loading}>
              {autoReplay ? <Pause size={13} /> : <Play size={13} />}
              {autoReplay ? 'Pause Replay' : 'Auto Degradation Replay'}
            </button>
            <button className="btn btn-sm" onClick={() => handleStep(1)} disabled={busy || loading}>
              <FastForward size={13} /> Step +1
            </button>
            <button className="btn btn-sm" onClick={handleReset} disabled={busy || loading}>
              <RotateCcw size={13} /> Reset to Healthy
            </button>
          </div>
        </div>
      </div>

      {toast && (
        <div className={`banner banner-${toast.type}`}>
          <AlertTriangle size={15} />
          <span>{toast.text}</span>
        </div>
      )}

      {!detail || !machine ? (
        <div className="panel empty-state">Loading telemetry history...</div>
      ) : (
        <>
          {/* Hero row: Gauge + Live Sensors + Drivers */}
          <div className="grid-asym">
            <div className="panel" style={{ display: 'grid', gridTemplateColumns: '210px 1fr', gap: 18, alignItems: 'center' }}>
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
                <HealthGauge score={machine.health_score} status={machine.status} size={190} />
                <div style={{ fontSize: 12.5, color: 'var(--text-secondary)', marginTop: 2 }}>
                  Target Fault: <strong style={{ color: 'var(--text-primary)' }}>{machine.target_failure_mode}</strong>
                </div>
              </div>

              <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
                <div>
                  <div style={{ fontSize: 17, fontWeight: 700 }}>{machine.name}</div>
                  <div style={{ fontSize: 12.5, color: 'var(--text-secondary)' }}>
                    {machine.code} · {machine.machine_type} · {machine.location} · {machine.manufacturer} ({machine.installed_year})
                  </div>
                </div>

                <div className="grid-3" style={{ gap: 10 }}>
                  {[
                    { label: 'Failure Risk', value: `${machine.failure_probability_pct.toFixed(1)}%`, color: machine.failure_probability >= 0.5 ? '#fda4af' : '#f1f5f9' },
                    { label: 'Anomaly Score', value: machine.anomaly_score.toFixed(3), color: machine.is_anomaly ? '#c4b5fd' : '#f1f5f9' },
                    { label: 'Likely Mode', value: machine.likely_failure_mode, color: machine.likely_failure_mode === 'Healthy' ? '#6ee7b7' : '#fcd34d' },
                  ].map((item) => (
                    <div key={item.label} style={{ background: 'rgba(10,18,33,0.7)', border: '1px solid var(--border)', borderRadius: 9, padding: '10px 12px' }}>
                      <div style={{ fontSize: 11, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.04em' }}>{item.label}</div>
                      <div className="mono" style={{ fontSize: 14.5, fontWeight: 700, color: item.color, marginTop: 3 }}>{item.value}</div>
                    </div>
                  ))}
                </div>

                {latest && (
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 8 }}>
                    {[
                      { k: 'Air / Proc Temp', v: `${latest.air_temp_c.toFixed(1)}° / ${latest.process_temp_c.toFixed(1)}°C` },
                      { k: 'RPM / Torque', v: `${latest.rpm.toFixed(0)} · ${latest.torque_nm.toFixed(1)} Nm` },
                      { k: 'Vibration', v: `${latest.vibration_mms.toFixed(2)} mm/s` },
                      { k: 'Wear / Press', v: `${latest.tool_wear_min.toFixed(0)}m · ${latest.pressure_bar.toFixed(1)} bar` },
                    ].map((s) => (
                      <div key={s.k} style={{ fontSize: 11.5, color: 'var(--text-secondary)', padding: '6px 8px', background: 'rgba(148,163,184,0.05)', borderRadius: 7 }}>
                        <div style={{ fontSize: 10.5, color: 'var(--text-muted)' }}>{s.k}</div>
                        <div className="mono" style={{ color: 'var(--text-primary)', fontWeight: 600, marginTop: 2 }}>{s.v}</div>
                      </div>
                    ))}
                  </div>
                )}

                <div style={{ display: 'flex', gap: 9, alignItems: 'flex-start', padding: '10px 12px', borderRadius: 9, background: 'rgba(6,182,212,0.08)', border: '1px solid rgba(6,182,212,0.22)', fontSize: 12.5 }}>
                  <Wrench size={15} color="#38bdf8" style={{ flexShrink: 0, marginTop: 2 }} />
                  <div>
                    <strong style={{ color: '#bae6fd' }}>Recommended Action: </strong>
                    <span style={{ color: 'var(--text-primary)' }}>{machine.recommended_action}</span>
                  </div>
                </div>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="panel-title">Top Sensor Drivers ("Why it's failing")</div>
                  <div className="panel-sub">Baseline z-score weighted by learned feature importance</div>
                </div>
              </div>
              <DriversList drivers={machine.top_drivers || []} compact />
            </div>
          </div>

          {/* Time-series charts with anomaly markers */}
          <div className="grid-2">
            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="panel-title">Health Score & Failure Probability</div>
                  <div className="panel-sub">Red dots indicate IsolationForest anomaly detections</div>
                </div>
              </div>
              <div style={{ width: '100%', height: 250 }}>
                <ResponsiveContainer>
                  <LineChart data={chartData} margin={{ top: 10, right: 12, left: -10, bottom: 0 }}>
                    <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                    <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 11 }} minTickGap={24} />
                    <YAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8, fontSize: 12 }}
                    />
                    <ReferenceLine y={75} stroke="#10b981" strokeDasharray="4 4" strokeOpacity={0.5} />
                    <ReferenceLine y={50} stroke="#f43f5e" strokeDasharray="4 4" strokeOpacity={0.6} />
                    <Line
                      type="monotone"
                      dataKey="health_score"
                      name="Health Score"
                      stroke="#06b6d4"
                      strokeWidth={2.2}
                      dot={<AnomalyDot />}
                      isAnimationActive={false}
                    />
                    <Line
                      type="monotone"
                      dataKey="failure_probability_pct"
                      name="Failure Prob (%)"
                      stroke="#f43f5e"
                      strokeWidth={1.8}
                      dot={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="panel-title">Vibration (mm/s) & Torque (Nm)</div>
                  <div className="panel-sub">Mechanical load & bearing signature over time</div>
                </div>
              </div>
              <div style={{ width: '100%', height: 250 }}>
                <ResponsiveContainer>
                  <LineChart data={chartData} margin={{ top: 10, right: 12, left: -10, bottom: 0 }}>
                    <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                    <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 11 }} minTickGap={24} />
                    <YAxis yAxisId="left" tick={{ fill: '#64748b', fontSize: 11 }} />
                    <YAxis yAxisId="right" orientation="right" tick={{ fill: '#64748b', fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8, fontSize: 12 }}
                    />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="vibration_mms"
                      name="Vibration (mm/s)"
                      stroke="#a78bfa"
                      strokeWidth={2.1}
                      dot={<AnomalyDot />}
                      isAnimationActive={false}
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="torque_nm"
                      name="Torque (Nm)"
                      stroke="#f59e0b"
                      strokeWidth={1.9}
                      dot={false}
                      isAnimationActive={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* Temperatures + Recent Alerts */}
          <div className="grid-2">
            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="panel-title">Thermal Profile & Tool Wear</div>
                  <div className="panel-sub">Air temp, process temp, and cumulative wear minutes</div>
                </div>
              </div>
              <div style={{ width: '100%', height: 225 }}>
                <ResponsiveContainer>
                  <LineChart data={chartData} margin={{ top: 8, right: 12, left: -10, bottom: 0 }}>
                    <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                    <XAxis dataKey="label" tick={{ fill: '#64748b', fontSize: 11 }} minTickGap={24} />
                    <YAxis yAxisId="t" tick={{ fill: '#64748b', fontSize: 11 }} />
                    <YAxis yAxisId="w" orientation="right" tick={{ fill: '#64748b', fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8, fontSize: 12 }}
                    />
                    <Line yAxisId="t" type="monotone" dataKey="process_temp_c" name="Process Temp (°C)" stroke="#fb7185" strokeWidth={2} dot={false} isAnimationActive={false} />
                    <Line yAxisId="t" type="monotone" dataKey="air_temp_c" name="Air Temp (°C)" stroke="#38bdf8" strokeWidth={1.8} dot={false} isAnimationActive={false} />
                    <Line yAxisId="w" type="monotone" dataKey="tool_wear_min" name="Tool Wear (min)" stroke="#10b981" strokeWidth={1.6} dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </div>

            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="panel-title">Machine Alert History</div>
                  <div className="panel-sub">{detail.alerts.length} alerts recorded for {machine.code}</div>
                </div>
              </div>
              {detail.alerts.length === 0 ? (
                <div className="empty-state" style={{ padding: '24px 10px' }}>No alerts recorded yet for this asset.</div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8, maxHeight: 225, overflowY: 'auto' }}>
                  {detail.alerts.map((a) => (
                    <div key={a.id} style={{ padding: '10px 12px', borderRadius: 9, background: 'rgba(10,18,33,0.7)', border: '1px solid var(--border)' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                        <span style={{ fontSize: 12.5, fontWeight: 600 }}>{a.title}</span>
                        <div style={{ display: 'flex', gap: 5 }}>
                          <StatusBadge status={a.severity} />
                          <StatusBadge status={a.status} />
                        </div>
                      </div>
                      <div style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>
                        Health {a.health_score.toFixed(1)} · Risk {a.failure_probability_pct.toFixed(1)}% · Seen {a.occurrence_count}×
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
