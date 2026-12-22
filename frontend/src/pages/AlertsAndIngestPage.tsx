import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Download,
  FileSpreadsheet,
  Upload,
  X,
} from 'lucide-react';
import { api } from '../api/client';
import { DriversList } from '../components/DriversList';
import { StatusBadge } from '../components/StatusBadge';
import type {
  AlertsResponse,
  AlertStatus,
  CsvIngestResponse,
  Machine,
  MaintenanceAlert,
  UploadBatchItem,
} from '../types/api';

interface AlertsAndIngestPageProps {
  machines: Machine[];
  initialTab?: 'alerts' | 'csv';
  onDataChanged: () => void;
}

export function AlertsAndIngestPage({
  machines,
  initialTab = 'alerts',
  onDataChanged,
}: AlertsAndIngestPageProps) {
  const [tab, setTab] = useState<'alerts' | 'csv'>(initialTab);
  const [alertsData, setAlertsData] = useState<AlertsResponse | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>('ALL');
  const [severityFilter, setSeverityFilter] = useState<string>('ALL');
  const [machineFilter, setMachineFilter] = useState<string>('ALL');
  const [selectedAlert, setSelectedAlert] = useState<MaintenanceAlert | null>(null);
  const [noteInput, setNoteInput] = useState('');
  const [assigneeInput, setAssigneeInput] = useState('');
  const [savingAlert, setSavingAlert] = useState(false);

  // CSV ingestion state
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvMachineId, setCsvMachineId] = useState<string>('');
  const [persistCsv, setPersistCsv] = useState<boolean>(false);
  const [csvResult, setCsvResult] = useState<CsvIngestResponse | null>(null);
  const [batches, setBatches] = useState<UploadBatchItem[]>([]);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  useEffect(() => {
    setTab(initialTab);
  }, [initialTab]);

  const loadAlerts = async () => {
    const res = await api.getAlerts({
      status: statusFilter,
      severity: severityFilter,
      machine_id: machineFilter !== 'ALL' ? Number(machineFilter) : undefined,
    });
    setAlertsData(res);
  };

  const loadBatches = async () => {
    const res = await api.getUploadBatches();
    setBatches(res);
  };

  useEffect(() => {
    loadAlerts().catch((e) => setError(e instanceof Error ? e.message : 'Failed to load alerts.'));
  }, [statusFilter, severityFilter, machineFilter]);

  useEffect(() => {
    loadBatches().catch(() => {});
  }, []);

  const openAlertDrawer = async (alertId: number) => {
    setError(null);
    try {
      const detail = await api.getAlertDetail(alertId);
      setSelectedAlert(detail);
      setNoteInput(detail.technician_notes || '');
      setAssigneeInput(detail.assigned_to || '');
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to load alert details.');
    }
  };

  const handleUpdateAlert = async (newStatus?: AlertStatus) => {
    if (!selectedAlert) return;
    setSavingAlert(true);
    setError(null);
    try {
      const updated = await api.updateAlert(selectedAlert.id, {
        status: newStatus,
        technician_notes: noteInput,
        assigned_to: assigneeInput,
      });
      setSelectedAlert(updated);
      setSuccess(`Alert #${updated.id} updated (${updated.status}).`);
      await loadAlerts();
      onDataChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Failed to update alert.');
    } finally {
      setSavingAlert(false);
    }
  };

  const handleCsvSubmit = async () => {
    if (!csvFile) return;
    setUploading(true);
    setError(null);
    setSuccess(null);
    try {
      const res = await api.uploadCsv(
        csvFile,
        csvMachineId ? Number(csvMachineId) : null,
        persistCsv && Boolean(csvMachineId)
      );
      setCsvResult(res);
      setSuccess(
        `Scored ${res.summary.valid_rows} row(s): ${res.summary.critical_count} critical, ${res.summary.anomalies_detected} anomalies detected.`
      );
      await loadBatches();
      if (res.persisted) {
        await loadAlerts();
        onDataChanged();
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'CSV upload failed.');
    } finally {
      setUploading(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {/* Header tabs + exports */}
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 12 }}>
        <div className="tabs">
          <button className={`tab-btn ${tab === 'alerts' ? 'active' : ''}`} onClick={() => setTab('alerts')}>
            Maintenance Alert Queue {alertsData ? `(${alertsData.summary.open + alertsData.summary.acknowledged + alertsData.summary.scheduled})` : ''}
          </button>
          <button className={`tab-btn ${tab === 'csv' ? 'active' : ''}`} onClick={() => setTab('csv')}>
            CSV Batch Scoring
          </button>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <a className="btn btn-sm" href={api.getExportUrl(tab === 'alerts' ? 'alerts' : 'fleet', 'csv')} download>
            <Download size={13} /> CSV
          </a>
          <a className="btn btn-sm" href={api.getExportUrl(tab === 'alerts' ? 'alerts' : 'fleet', 'json')} download>
            <Download size={13} /> JSON
          </a>
          <a className="btn btn-sm btn-primary" href={api.getExportUrl(tab === 'alerts' ? 'alerts' : 'fleet', 'xlsx')} download>
            <FileSpreadsheet size={13} /> Excel (.xlsx)
          </a>
        </div>
      </div>

      {error && <div className="banner banner-error"><AlertTriangle size={15} /> {error}</div>}
      {success && <div className="banner banner-success">{success}</div>}

      {tab === 'alerts' ? (
        <>
          {alertsData && (
            <div className="kpi-grid" style={{ marginBottom: 0 }}>
              <div className="kpi-card">
                <div className="kpi-label">Open</div>
                <div className="kpi-value" style={{ color: '#fda4af' }}>{alertsData.summary.open}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Acknowledged</div>
                <div className="kpi-value" style={{ color: '#fcd34d' }}>{alertsData.summary.acknowledged}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Scheduled</div>
                <div className="kpi-value" style={{ color: '#67e8f9' }}>{alertsData.summary.scheduled}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Resolved</div>
                <div className="kpi-value" style={{ color: '#6ee7b7' }}>{alertsData.summary.resolved}</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Critical Active</div>
                <div className="kpi-value" style={{ color: '#f43f5e' }}>{alertsData.summary.critical_active}</div>
              </div>
            </div>
          )}

          <div className="panel">
            <div className="panel-header" style={{ flexWrap: 'wrap' }}>
              <div>
                <div className="panel-title">Prioritized Alert Queue</div>
                <div className="panel-sub">Auto-deduplicated per machine & failure mode · Click a row to manage work order</div>
              </div>
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                <select className="select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                  <option value="ALL">All Statuses</option>
                  <option value="OPEN">OPEN</option>
                  <option value="ACKNOWLEDGED">ACKNOWLEDGED</option>
                  <option value="SCHEDULED">SCHEDULED</option>
                  <option value="RESOLVED">RESOLVED</option>
                </select>
                <select className="select" value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
                  <option value="ALL">All Severities</option>
                  <option value="CRITICAL">CRITICAL</option>
                  <option value="WARNING">WARNING</option>
                  <option value="WATCH">WATCH</option>
                </select>
                <select className="select" value={machineFilter} onChange={(e) => setMachineFilter(e.target.value)}>
                  <option value="ALL">All Machines</option>
                  {machines.map((m) => (
                    <option key={m.id} value={m.id}>{m.code}</option>
                  ))}
                </select>
              </div>
            </div>

            {!alertsData || alertsData.alerts.length === 0 ? (
              <div className="empty-state">No alerts match your current filters.</div>
            ) : (
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>ID</th>
                      <th>Machine</th>
                      <th>Severity</th>
                      <th>Failure Mode</th>
                      <th>Health</th>
                      <th>Risk</th>
                      <th>Seen</th>
                      <th>Status</th>
                      <th>Assigned</th>
                      <th>Updated</th>
                    </tr>
                  </thead>
                  <tbody>
                    {alertsData.alerts.map((a) => (
                      <tr key={a.id} onClick={() => openAlertDrawer(a.id)} style={{ cursor: 'pointer' }}>
                        <td className="mono" style={{ color: 'var(--text-muted)' }}>#{a.id}</td>
                        <td>
                          <div className="mono" style={{ fontWeight: 600, color: 'var(--accent)', fontSize: 12 }}>{a.machine_code}</div>
                          <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>{a.machine_name}</div>
                        </td>
                        <td><StatusBadge status={a.severity} /></td>
                        <td style={{ fontWeight: 500 }}>{a.failure_mode}</td>
                        <td className="mono">{a.health_score.toFixed(1)}</td>
                        <td className="mono">{a.failure_probability_pct.toFixed(1)}%</td>
                        <td className="mono">{a.occurrence_count}×</td>
                        <td><StatusBadge status={a.status} /></td>
                        <td style={{ color: a.assigned_to ? 'var(--text-primary)' : 'var(--text-muted)' }}>
                          {a.assigned_to || 'Unassigned'}
                        </td>
                        <td style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>
                          {new Date(a.updated_at).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </>
      ) : (
        /* CSV Batch Scoring Tab */
        <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
          <div className="grid-2">
            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="panel-title">Upload Telemetry CSV for Batch ML Scoring</div>
                  <div className="panel-sub">Validates columns, supports common aliases, and scores every row with both models</div>
                </div>
                <a className="btn btn-sm" href={api.getTemplateUrl()} download>
                  <Download size={13} /> Sample CSV
                </a>
              </div>

              <div className="dropzone">
                <Upload size={28} color="#06b6d4" style={{ marginBottom: 10 }} />
                <div style={{ fontSize: 14, fontWeight: 600, marginBottom: 6 }}>
                  {csvFile ? csvFile.name : 'Choose a sensor telemetry CSV file'}
                </div>
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginBottom: 14 }}>
                  Required sensors: air_temp_c, process_temp_c, rpm, torque_nm, vibration_mms, tool_wear_min, pressure_bar
                </div>
                <input
                  type="file"
                  accept=".csv"
                  onChange={(e) => setCsvFile(e.target.files?.[0] || null)}
                  style={{ fontSize: 12.5 }}
                />
              </div>

              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center', marginTop: 14 }}>
                <select className="select" value={csvMachineId} onChange={(e) => setCsvMachineId(e.target.value)} style={{ flex: 1 }}>
                  <option value="">Use Fleet Healthy Baseline (Preview Only)</option>
                  {machines.map((m) => (
                    <option key={m.id} value={m.id}>Compare against {m.code} — {m.name}</option>
                  ))}
                </select>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12.5, color: 'var(--text-secondary)' }}>
                  <input
                    type="checkbox"
                    checked={persistCsv}
                    disabled={!csvMachineId}
                    onChange={(e) => setPersistCsv(e.target.checked)}
                  />
                  Save readings to machine
                </label>
                <button className="btn btn-primary" disabled={!csvFile || uploading} onClick={handleCsvSubmit}>
                  {uploading ? 'Scoring...' : 'Run Batch Scoring'}
                </button>
              </div>
            </div>

            <div className="panel">
              <div className="panel-title" style={{ marginBottom: 10 }}>Recent Upload Batches</div>
              {batches.length === 0 ? (
                <div className="empty-state" style={{ padding: '28px 12px' }}>
                  No CSV batches uploaded yet. Download the Sample CSV to test right away!
                </div>
              ) : (
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>File</th>
                        <th>Rows</th>
                        <th>Anom.</th>
                        <th>Crit.</th>
                        <th>Avg Health</th>
                      </tr>
                    </thead>
                    <tbody>
                      {batches.map((b) => (
                        <tr key={b.id}>
                          <td style={{ fontWeight: 500 }}>{b.filename}</td>
                          <td className="mono">{b.valid_rows}</td>
                          <td className="mono" style={{ color: '#c4b5fd' }}>{b.anomalies_detected}</td>
                          <td className="mono" style={{ color: '#fda4af' }}>{b.critical_count}</td>
                          <td className="mono">{b.avg_health_score.toFixed(1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          {csvResult && (
            <div className="panel">
              <div className="panel-header">
                <div>
                  <div className="panel-title">Scored Batch Results — {csvResult.filename}</div>
                  <div className="panel-sub">
                    {csvResult.summary.valid_rows} valid · {csvResult.summary.error_rows} skipped · Avg Health {csvResult.summary.avg_health_score}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 8 }}>
                  <span className="badge badge-healthy">{csvResult.summary.healthy_count} Healthy</span>
                  <span className="badge badge-watch">{csvResult.summary.watch_count} Watch</span>
                  <span className="badge badge-critical">{csvResult.summary.critical_count} Critical</span>
                </div>
              </div>
              <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>#</th>
                      <th>Temp (°C)</th>
                      <th>RPM</th>
                      <th>Torque</th>
                      <th>Vib</th>
                      <th>Wear</th>
                      <th>Health</th>
                      <th>Status</th>
                      <th>Risk</th>
                      <th>Anomaly</th>
                      <th>Failure Mode</th>
                      <th>Top Driver</th>
                    </tr>
                  </thead>
                  <tbody>
                    {csvResult.results.map((r) => (
                      <tr key={r.row_index}>
                        <td className="mono">{r.row_index}</td>
                        <td className="mono">{r.air_temp_c.toFixed(1)} / {r.process_temp_c.toFixed(1)}</td>
                        <td className="mono">{r.rpm.toFixed(0)}</td>
                        <td className="mono">{r.torque_nm.toFixed(1)}</td>
                        <td className="mono">{r.vibration_mms.toFixed(1)}</td>
                        <td className="mono">{r.tool_wear_min.toFixed(0)}</td>
                        <td className="mono" style={{ fontWeight: 700 }}>{r.health_score.toFixed(1)}</td>
                        <td><StatusBadge status={r.status} /></td>
                        <td className="mono">{r.failure_probability_pct.toFixed(1)}%</td>
                        <td>
                          <span className={`badge ${r.is_anomaly ? 'badge-critical' : 'badge-healthy'}`}>
                            {r.is_anomaly ? 'YES' : 'NO'}
                          </span>
                        </td>
                        <td style={{ fontWeight: 500 }}>{r.predicted_failure_mode}</td>
                        <td style={{ fontSize: 11.5, color: 'var(--text-secondary)' }}>{r.top_driver}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Alert Work-Order Drawer */}
      {selectedAlert && (
        <div className="drawer-backdrop" onClick={() => setSelectedAlert(null)}>
          <div className="drawer-panel" onClick={(e) => e.stopPropagation()}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 12 }}>
              <div>
                <div style={{ display: 'flex', gap: 6, marginBottom: 6 }}>
                  <StatusBadge status={selectedAlert.severity} />
                  <StatusBadge status={selectedAlert.status} />
                  <span className="badge badge-neutral mono">#{selectedAlert.id}</span>
                </div>
                <h2 style={{ fontSize: 17, fontWeight: 700 }}>{selectedAlert.title}</h2>
                <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 2 }}>
                  {selectedAlert.machine_code} · {selectedAlert.machine_name} · Seen {selectedAlert.occurrence_count}×
                </div>
              </div>
              <button className="btn btn-sm" onClick={() => setSelectedAlert(null)}>
                <X size={15} />
              </button>
            </div>

            <div style={{ padding: 12, borderRadius: 10, background: 'rgba(10,18,33,0.75)', border: '1px solid var(--border)', fontSize: 12.5, lineHeight: 1.5 }}>
              {selectedAlert.message}
            </div>

            <div style={{ padding: 12, borderRadius: 10, background: 'rgba(6,182,212,0.08)', border: '1px solid rgba(6,182,212,0.25)', fontSize: 12.5 }}>
              <strong style={{ color: '#bae6fd' }}>Recommended Action:</strong> {selectedAlert.recommended_action}
            </div>

            <div>
              <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)', marginBottom: 8, textTransform: 'uppercase' }}>
                Sensor Drivers at Trigger
              </div>
              <DriversList drivers={selectedAlert.top_drivers} compact />
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, paddingTop: 10, borderTop: '1px solid var(--border)' }}>
              <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)', textTransform: 'uppercase' }}>
                Work-Order Workflow
              </div>
              <input
                className="input"
                placeholder="Assign technician (e.g., R. Patel)"
                value={assigneeInput}
                onChange={(e) => setAssigneeInput(e.target.value)}
              />
              <textarea
                className="textarea"
                rows={3}
                placeholder="Technician inspection notes, parts ordered, root cause..."
                value={noteInput}
                onChange={(e) => setNoteInput(e.target.value)}
              />
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                <button className="btn btn-sm" disabled={savingAlert} onClick={() => handleUpdateAlert()}>
                  Save Notes
                </button>
                {selectedAlert.status !== 'ACKNOWLEDGED' && (
                  <button className="btn btn-sm" disabled={savingAlert} onClick={() => handleUpdateAlert('ACKNOWLEDGED')}>
                    Acknowledge
                  </button>
                )}
                {selectedAlert.status !== 'SCHEDULED' && (
                  <button className="btn btn-sm" disabled={savingAlert} onClick={() => handleUpdateAlert('SCHEDULED')}>
                    Schedule
                  </button>
                )}
                {selectedAlert.status !== 'RESOLVED' ? (
                  <button className="btn btn-primary btn-sm" disabled={savingAlert} onClick={() => handleUpdateAlert('RESOLVED')}>
                    Resolve Work Order
                  </button>
                ) : (
                  <button className="btn btn-danger btn-sm" disabled={savingAlert} onClick={() => handleUpdateAlert('OPEN')}>
                    Reopen
                  </button>
                )}
              </div>
            </div>

            {/* Audit Log */}
            <div style={{ paddingTop: 10, borderTop: '1px solid var(--border)' }}>
              <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--text-secondary)', marginBottom: 8, textTransform: 'uppercase' }}>
                Audit Log
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {(selectedAlert.audit_logs || []).map((log) => (
                  <div key={log.id} style={{ fontSize: 12, padding: '8px 10px', borderRadius: 8, background: 'rgba(10,18,33,0.65)', border: '1px solid var(--border)' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: 2 }}>
                      <strong style={{ color: '#bae6fd' }}>{log.actor}</strong>
                      <span style={{ color: 'var(--text-muted)', fontSize: 11 }}>
                        {new Date(log.created_at).toLocaleString()}
                      </span>
                    </div>
                    <div style={{ color: 'var(--text-secondary)' }}>{log.note}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
