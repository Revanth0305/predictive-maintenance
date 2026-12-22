import type {
  AlertsResponse,
  AlertStatus,
  CsvIngestResponse,
  FleetSummary,
  Machine,
  MachineDetailResponse,
  MaintenanceAlert,
  ModelMetrics,
  ModelRunItem,
  PredictResponse,
  SensorPayload,
  UploadBatchItem,
} from '../types/api';

const BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) msg = String(body.detail);
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getHealth: () => request<{ status: string; model_version: string; alert_threshold: number }>('/api/health'),
  getFleetSummary: () => request<FleetSummary>('/api/fleet/summary'),
  getMachines: () => request<Machine[]>('/api/machines'),
  getMachineDetail: (id: number, limit = 72) => request<MachineDetailResponse>(`/api/machines/${id}?limit=${limit}`),
  ingestReading: (machineId: number, payload: SensorPayload) =>
    request<{ machine: Machine; prediction: PredictResponse; alert_triggered: MaintenanceAlert | null }>(
      `/api/machines/${machineId}/readings`,
      { method: 'POST', body: JSON.stringify(payload) }
    ),
  simulateStep: (machineId: number, steps = 1) =>
    request<{ machine: Machine; degradation_step: number; prediction: PredictResponse; alert_triggered: MaintenanceAlert | null }>(
      `/api/machines/${machineId}/simulate-step?steps=${steps}`,
      { method: 'POST' }
    ),
  resetDegradation: (machineId: number) =>
    request<{ machine: Machine }>(`/api/machines/${machineId}/reset-degradation`, { method: 'POST' }),
  predictWhatIf: (payload: SensorPayload & { machine_id?: number | null; threshold?: number | null }) =>
    request<PredictResponse>('/api/predict', { method: 'POST', body: JSON.stringify(payload) }),
  getAlerts: (params?: { status?: string; severity?: string; machine_id?: number }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set('status', params.status);
    if (params?.severity) qs.set('severity', params.severity);
    if (params?.machine_id != null) qs.set('machine_id', String(params.machine_id));
    const q = qs.toString();
    return request<AlertsResponse>(`/api/alerts${q ? `?${q}` : ''}`);
  },
  getAlertDetail: (id: number) => request<MaintenanceAlert>(`/api/alerts/${id}`),
  updateAlert: (
    id: number,
    payload: {
      status?: AlertStatus;
      technician_notes?: string;
      assigned_to?: string;
      scheduled_for?: string | null;
      note?: string;
    }
  ) => request<MaintenanceAlert>(`/api/alerts/${id}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  getModelMetrics: () => request<ModelMetrics>('/api/model/metrics'),
  getModelRuns: () => request<ModelRunItem[]>('/api/model/runs'),
  retrainModel: (payload: { algorithm: 'random_forest' | 'gradient_boosting'; n_samples: number; seed: number; notes?: string }) =>
    request<ModelMetrics>('/api/model/retrain', { method: 'POST', body: JSON.stringify(payload) }),
  updateThreshold: (threshold: number) =>
    request<{ threshold: number; model_version: string }>('/api/model/threshold', {
      method: 'PATCH',
      body: JSON.stringify({ threshold }),
    }),
  uploadCsv: (file: File, targetMachineId: number | null, persistReadings: boolean) => {
    const fd = new FormData();
    fd.append('file', file);
    if (targetMachineId != null) fd.append('target_machine_id', String(targetMachineId));
    fd.append('persist_readings', String(persistReadings));
    return request<CsvIngestResponse>('/api/ingest/csv', { method: 'POST', body: fd });
  },
  getUploadBatches: () => request<UploadBatchItem[]>('/api/ingest/batches'),
  getTemplateUrl: () => `${BASE}/api/ingest/template`,
  getExportUrl: (target: 'fleet' | 'alerts' | 'readings', format: 'csv' | 'json' | 'xlsx') =>
    `${BASE}/api/exports/${target}?format=${format}`,
};
