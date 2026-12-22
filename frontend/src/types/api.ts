export type HealthStatus = 'HEALTHY' | 'WATCH' | 'CRITICAL';
export type AlertSeverity = 'CRITICAL' | 'WARNING' | 'WATCH';
export type AlertStatus = 'OPEN' | 'ACKNOWLEDGED' | 'SCHEDULED' | 'RESOLVED';

export interface SensorDriver {
  feature: string;
  label: string;
  unit: string;
  value: number;
  baseline_mean: number;
  z_score: number;
  impact: number;
  direction: 'above' | 'below';
  summary: string;
  severity: 'critical' | 'warning' | 'normal';
}

export interface SparkPoint {
  t: string;
  health_score: number;
  is_anomaly: boolean;
}

export interface BaselineStats {
  mean: number;
  std: number;
}

export interface SensorPayload {
  air_temp_c: number;
  process_temp_c: number;
  rpm: number;
  torque_nm: number;
  vibration_mms: number;
  tool_wear_min: number;
  pressure_bar: number;
}

export interface Machine {
  id: number;
  code: string;
  name: string;
  machine_type: string;
  location: string;
  manufacturer: string;
  installed_year: number;
  target_failure_mode: string;
  status: HealthStatus;
  health_score: number;
  failure_probability: number;
  failure_probability_pct: number;
  anomaly_score: number;
  is_anomaly: boolean;
  likely_failure_mode: string;
  top_drivers: SensorDriver[];
  recommended_action: string;
  degradation_step: number;
  baseline: Record<string, BaselineStats>;
  nominal: SensorPayload;
  last_reading_at: string | null;
  open_alerts_count?: number;
  sparkline?: SparkPoint[];
}

export interface SensorReading extends SensorPayload {
  id: number;
  machine_id: number;
  recorded_at: string;
  temp_delta_c: number;
  mechanical_power_kw: number;
  failure_probability: number;
  failure_probability_pct: number;
  anomaly_score: number;
  is_anomaly: boolean;
  drift_score: number;
  health_score: number;
  status: HealthStatus;
  predicted_failure_mode: string;
  sensor_drivers: SensorDriver[];
  source: string;
}

export interface AlertAuditLog {
  id: number;
  from_status: string | null;
  to_status: string;
  note: string;
  actor: string;
  created_at: string;
}

export interface MaintenanceAlert {
  id: number;
  machine_id: number;
  machine_code: string;
  machine_name: string;
  severity: AlertSeverity;
  title: string;
  failure_mode: string;
  message: string;
  trigger_source: string;
  health_score: number;
  failure_probability: number;
  failure_probability_pct: number;
  anomaly_score: number;
  top_drivers: SensorDriver[];
  recommended_action: string;
  status: AlertStatus;
  technician_notes: string;
  assigned_to: string;
  scheduled_for: string | null;
  resolved_at: string | null;
  occurrence_count: number;
  created_at: string;
  updated_at: string;
  audit_logs?: AlertAuditLog[];
}

export interface FleetSummary {
  kpis: {
    total_machines: number;
    avg_health_score: number;
    healthy_count: number;
    watch_count: number;
    critical_count: number;
    open_alerts: number;
    critical_alerts: number;
    anomalies_24h: number;
    total_readings: number;
  };
  status_distribution: Array<{ name: string; value: number; color: string }>;
  failure_mode_distribution: Array<{ mode: string; count: number }>;
  fleet_trend: Array<{ time: string; avg_health: number; min_health: number }>;
  machines: Machine[];
  model_version: string;
  alert_threshold: number;
}

export interface MachineDetailResponse {
  machine: Machine;
  latest_reading: SensorReading | null;
  readings: SensorReading[];
  alerts: MaintenanceAlert[];
}

export interface PredictResponse {
  failure_probability: number;
  failure_probability_pct: number;
  anomaly_score: number;
  is_anomaly: boolean;
  drift_score: number;
  health_score: number;
  status: HealthStatus;
  predicted_failure_mode: string;
  mode_breakdown: Array<{ mode: string; probability: number }>;
  top_drivers: SensorDriver[];
  recommended_action: string;
  threshold_used: number;
  model_version: string;
  temp_delta_c: number;
  mechanical_power_kw: number;
  machine_code?: string | null;
}

export interface ThresholdMetric {
  threshold: number;
  precision: number;
  recall: number;
  f1: number;
  accuracy: number;
  tn: number;
  fp: number;
  fn: number;
  tp: number;
}

export interface ModelMetrics {
  id: number;
  version: string;
  algorithm: string;
  trained_at: string;
  n_samples: number;
  n_train: number;
  n_test: number;
  positive_rate: number;
  default_threshold: number;
  active_threshold: number;
  roc_auc: number;
  precision: number;
  recall: number;
  f1: number;
  accuracy: number;
  confusion_matrix: { tn: number; fp: number; fn: number; tp: number };
  roc_curve: Array<{ x: number; y: number }>;
  pr_curve: Array<{ x: number; y: number }>;
  threshold_metrics: ThresholdMetric[];
  feature_importance: Array<{ feature: string; label: string; kind: string; importance: number }>;
  failure_mode_metrics: Array<{ mode: string; precision: number; recall: number; f1: number; support: number }>;
  isolation_stats: {
    healthy_mean_score: number;
    failure_mean_score: number;
    healthy_flagged_rate: number;
    failure_flagged_rate: number;
    total_test_anomalies: number;
  };
  is_active: boolean;
  notes: string;
}

export interface ModelRunItem {
  id: number;
  version: string;
  algorithm: string;
  trained_at: string;
  n_samples: number;
  roc_auc: number;
  precision: number;
  recall: number;
  f1: number;
  accuracy: number;
  is_active: boolean;
  notes: string;
}

export interface AlertsResponse {
  summary: {
    total: number;
    open: number;
    acknowledged: number;
    scheduled: number;
    resolved: number;
    critical_active: number;
  };
  alerts: MaintenanceAlert[];
}

export interface CsvScoredRow extends SensorPayload {
  row_index: number;
  health_score: number;
  status: HealthStatus;
  failure_probability_pct: number;
  anomaly_score: number;
  is_anomaly: boolean;
  predicted_failure_mode: string;
  top_driver: string;
  recommended_action: string;
}

export interface CsvIngestResponse {
  batch_id: number;
  filename: string;
  machine_code: string | null;
  persisted: boolean;
  column_mapping: Record<string, string>;
  summary: {
    total_rows: number;
    valid_rows: number;
    error_rows: number;
    healthy_count: number;
    watch_count: number;
    critical_count: number;
    anomalies_detected: number;
    avg_health_score: number;
  };
  row_errors: Array<{ row: number; errors: string[] }>;
  results: CsvScoredRow[];
}

export interface UploadBatchItem {
  id: number;
  filename: string;
  machine_code: string | null;
  row_count: number;
  valid_rows: number;
  anomalies_detected: number;
  critical_count: number;
  watch_count: number;
  avg_health_score: number;
  created_at: string;
}
