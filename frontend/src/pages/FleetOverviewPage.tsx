import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Cpu,
  FastForward,
  ShieldAlert,
  ShieldCheck,
  Zap,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  Pie,
  PieChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { StatusBadge, statusColor } from '../components/StatusBadge';
import type { FleetSummary, Machine } from '../types/api';

interface FleetOverviewPageProps {
  fleet: FleetSummary;
  onInspectMachine: (machineId: number) => void;
  onQuickStep: (machineId: number) => void;
  steppingId: number | null;
}

export function FleetOverviewPage({ fleet, onInspectMachine, onQuickStep, steppingId }: FleetOverviewPageProps) {
  const { kpis, fleet_trend, status_distribution, machines } = fleet;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      {/* Top KPI strip */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">
            <span>Fleet Avg Health</span>
            <Activity size={14} color="#06b6d4" />
          </div>
          <div className="kpi-value" style={{ color: statusColor(kpis.avg_health_score >= 75 ? 'HEALTHY' : kpis.avg_health_score >= 50 ? 'WATCH' : 'CRITICAL') }}>
            {kpis.avg_health_score.toFixed(1)}
            <span style={{ fontSize: 15, color: 'var(--text-muted)', marginLeft: 3 }}>/100</span>
          </div>
          <div className="kpi-foot">{kpis.total_readings.toLocaleString()} scored telemetry points</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Healthy Assets</span>
            <ShieldCheck size={14} color="#10b981" />
          </div>
          <div className="kpi-value" style={{ color: '#6ee7b7' }}>
            {kpis.healthy_count}
            <span style={{ fontSize: 15, color: 'var(--text-muted)', marginLeft: 4 }}>/ {kpis.total_machines}</span>
          </div>
          <div className="kpi-foot">Score 75–100 nominal band</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Watch / At-Risk</span>
            <AlertTriangle size={14} color="#f59e0b" />
          </div>
          <div className="kpi-value" style={{ color: '#fcd34d' }}>
            {kpis.watch_count}
          </div>
          <div className="kpi-foot">Score 50–74 drifting assets</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Critical Assets</span>
            <ShieldAlert size={14} color="#f43f5e" />
          </div>
          <div className="kpi-value" style={{ color: '#fda4af' }}>
            {kpis.critical_count}
          </div>
          <div className="kpi-foot">{kpis.critical_alerts} active critical alerts</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Anomalies (24h)</span>
            <Zap size={14} color="#a78bfa" />
          </div>
          <div className="kpi-value" style={{ color: '#c4b5fd' }}>
            {kpis.anomalies_24h}
          </div>
          <div className="kpi-foot">Flagged by IsolationForest</div>
        </div>
      </div>

      {/* Charts Row */}
      <div className="grid-asym">
        <div className="panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">Fleet Health Score Trend (24h)</div>
              <div className="panel-sub">Average & minimum equipment health across all {kpis.total_machines} industrial assets</div>
            </div>
            <span className="badge badge-info mono">THR {(fleet.alert_threshold * 100).toFixed(0)}%</span>
          </div>
          <div style={{ width: '100%', height: 245 }}>
            <ResponsiveContainer>
              <AreaChart data={fleet_trend} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <defs>
                  <linearGradient id="fleetAvgGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#06b6d4" stopOpacity={0.35} />
                    <stop offset="95%" stopColor="#06b6d4" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                <XAxis dataKey="time" tick={{ fill: '#64748b', fontSize: 11 }} tickFormatter={(v: string) => v.slice(6)} />
                <YAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 11 }} />
                <Tooltip
                  contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8, fontSize: 12 }}
                />
                <ReferenceLine y={75} stroke="#10b981" strokeDasharray="4 4" strokeOpacity={0.5} />
                <ReferenceLine y={50} stroke="#f43f5e" strokeDasharray="4 4" strokeOpacity={0.6} />
                <Area type="monotone" dataKey="avg_health" name="Avg Health" stroke="#06b6d4" strokeWidth={2.2} fill="url(#fleetAvgGrad)" />
                <Line type="monotone" dataKey="min_health" name="Min Health" stroke="#f43f5e" strokeWidth={1.6} dot={false} strokeDasharray="4 3" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel" style={{ display: 'flex', flexDirection: 'column' }}>
          <div className="panel-header">
            <div>
              <div className="panel-title">Asset Health Distribution</div>
              <div className="panel-sub">Current dual-model status breakdown</div>
            </div>
          </div>
          <div style={{ width: '100%', height: 180 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie
                  data={status_distribution}
                  dataKey="value"
                  nameKey="name"
                  cx="50%"
                  cy="50%"
                  innerRadius={52}
                  outerRadius={78}
                  paddingAngle={4}
                  stroke="none"
                >
                  {status_distribution.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8, fontSize: 12 }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div style={{ display: 'flex', justifyContent: 'space-around', marginTop: 8 }}>
            {status_distribution.map((item) => (
              <div key={item.name} style={{ textAlign: 'center' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6, justifyContent: 'center', fontSize: 12, color: 'var(--text-secondary)' }}>
                  <span style={{ width: 8, height: 8, borderRadius: '50%', background: item.color }} />
                  {item.name}
                </div>
                <div className="mono" style={{ fontSize: 18, fontWeight: 700, marginTop: 2 }}>{item.value}</div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Machine Fleet Cards */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <div className="panel-title">Monitored Industrial Fleet</div>
            <div className="panel-sub">Click any machine to inspect sensor time-series, anomaly spikes, and run Degradation Replay</div>
          </div>
          <span className="badge badge-neutral">
            <Cpu size={12} /> {machines.length} Assets Online
          </span>
        </div>

        <div className="machine-grid">
          {machines.map((m: Machine) => {
            const color = statusColor(m.status);
            const topDriver = m.top_drivers?.[0];
            return (
              <div key={m.id} className={`machine-card status-${m.status}`}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 }}>
                  <div style={{ minWidth: 0 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginBottom: 3 }}>
                      <span className="mono" style={{ fontSize: 11.5, color: 'var(--accent)', fontWeight: 600 }}>{m.code}</span>
                      <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>{m.machine_type}</span>
                    </div>
                    <div style={{ fontSize: 14.5, fontWeight: 600, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {m.name}
                    </div>
                    <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', marginTop: 1 }}>{m.location}</div>
                  </div>
                  <StatusBadge status={m.status} />
                </div>

                {/* Health Score + Sparkline */}
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 112px', gap: 12, alignItems: 'center' }}>
                  <div>
                    <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', marginBottom: 5 }}>
                      <span style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>Health Score</span>
                      <span className="mono" style={{ fontSize: 20, fontWeight: 700, color }}>{m.health_score.toFixed(1)}</span>
                    </div>
                    <div className="health-bar-track">
                      <div className="health-bar-fill" style={{ width: `${m.health_score}%`, background: color }} />
                    </div>
                  </div>
                  <div style={{ height: 42 }}>
                    <ResponsiveContainer>
                      <LineChart data={m.sparkline || []}>
                        <Line
                          type="monotone"
                          dataKey="health_score"
                          stroke={color}
                          strokeWidth={1.8}
                          dot={false}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                {/* ML metrics row */}
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, color: 'var(--text-secondary)', paddingTop: 6, borderTop: '1px solid var(--border)' }}>
                  <span>
                    Fail Risk: <strong className="mono" style={{ color: 'var(--text-primary)' }}>{m.failure_probability_pct.toFixed(1)}%</strong>
                  </span>
                  <span>
                    Anomaly: <strong className="mono" style={{ color: m.is_anomaly ? '#fda4af' : 'var(--text-primary)' }}>{m.anomaly_score.toFixed(2)}</strong>
                  </span>
                  <span>
                    Alerts: <strong className="mono" style={{ color: (m.open_alerts_count || 0) > 0 ? '#fcd34d' : 'var(--text-primary)' }}>{m.open_alerts_count || 0}</strong>
                  </span>
                </div>

                {/* Driver & failure mode */}
                <div style={{ fontSize: 11.5, color: 'var(--text-secondary)', background: 'rgba(10, 18, 33, 0.65)', padding: '7px 10px', borderRadius: 8, border: '1px solid var(--border)' }}>
                  <span style={{ color: m.likely_failure_mode === 'Healthy' ? '#6ee7b7' : '#fcd34d', fontWeight: 600 }}>
                    {m.likely_failure_mode}
                  </span>
                  {topDriver && <span style={{ color: 'var(--text-muted)' }}> · {topDriver.summary}</span>}
                </div>

                {/* Actions */}
                <div style={{ display: 'flex', gap: 8, marginTop: 2 }}>
                  <button className="btn btn-primary btn-sm" style={{ flex: 1 }} onClick={() => onInspectMachine(m.id)}>
                    Inspect <ArrowRight size={13} />
                  </button>
                  <button
                    className="btn btn-sm"
                    disabled={steppingId === m.id}
                    onClick={() => onQuickStep(m.id)}
                    title="Advance machine by 1 degradation step"
                  >
                    <FastForward size={13} /> {steppingId === m.id ? '...' : 'Step +1'}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
