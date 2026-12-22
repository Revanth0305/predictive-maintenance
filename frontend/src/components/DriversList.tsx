import type { SensorDriver } from '../types/api';

export function DriversList({ drivers, compact = false }: { drivers: SensorDriver[]; compact?: boolean }) {
  if (!drivers.length) {
    return <p style={{ fontSize: 13, color: 'var(--text-muted)' }}>No significant sensor deviations detected.</p>;
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: compact ? 8 : 10 }}>
      {drivers.map((d) => {
        const absZ = Math.min(Math.abs(d.z_score), 5);
        const pct = Math.max(8, (absZ / 5) * 100);
        const barColor =
          d.severity === 'critical' ? '#f43f5e' : d.severity === 'warning' ? '#f59e0b' : '#38bdf8';

        return (
          <div
            key={d.feature}
            style={{
              padding: compact ? '8px 10px' : '10px 12px',
              background: 'rgba(10, 18, 33, 0.72)',
              border: '1px solid var(--border)',
              borderRadius: 9,
            }}
          >
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 5 }}>
              <span style={{ fontSize: 12.5, fontWeight: 600 }}>{d.label}</span>
              <span className="mono" style={{ fontSize: 11.5, color: barColor, fontWeight: 600 }}>
                {d.z_score >= 0 ? '+' : ''}
                {d.z_score.toFixed(2)}σ
              </span>
            </div>
            <div className="health-bar-track" style={{ height: 5, marginBottom: 5 }}>
              <div className="health-bar-fill" style={{ width: `${pct}%`, background: barColor }} />
            </div>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 11, color: 'var(--text-secondary)' }}>
              <span>
                Actual: <strong className="mono" style={{ color: 'var(--text-primary)' }}>{d.value}</strong> {d.unit}
              </span>
              <span>
                Baseline: <span className="mono">{d.baseline_mean}</span> {d.unit}
              </span>
            </div>
          </div>
        );
      })}
    </div>
  );
}
