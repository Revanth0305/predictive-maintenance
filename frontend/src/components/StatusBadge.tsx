import type { AlertSeverity, AlertStatus, HealthStatus } from '../types/api';

export function statusColor(status: HealthStatus | string): string {
  if (status === 'HEALTHY') return '#10b981';
  if (status === 'WATCH' || status === 'WARNING') return '#f59e0b';
  if (status === 'CRITICAL') return '#f43f5e';
  return '#38bdf8';
}

export function StatusBadge({ status }: { status: HealthStatus | AlertSeverity | AlertStatus | string }) {
  const s = status.toUpperCase();
  let cls = 'badge-neutral';
  if (s === 'HEALTHY' || s === 'RESOLVED') cls = 'badge-healthy';
  else if (s === 'WATCH' || s === 'WARNING' || s === 'ACKNOWLEDGED') cls = 'badge-watch';
  else if (s === 'CRITICAL' || s === 'OPEN') cls = 'badge-critical';
  else if (s === 'SCHEDULED') cls = 'badge-info';

  return <span className={`badge ${cls}`}>{status}</span>;
}
