import { render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import App from './App';
import { api } from './api/client';

vi.mock('./api/client', () => ({
  api: {
    getFleetSummary: vi.fn().mockResolvedValue({
      kpis: {
        total_machines: 2,
        avg_health_score: 72.4,
        healthy_count: 1,
        watch_count: 0,
        critical_count: 1,
        open_alerts: 2,
        critical_alerts: 1,
        anomalies_24h: 4,
        total_readings: 96,
      },
      status_distribution: [
        { name: 'Healthy', value: 1, color: '#10b981' },
        { name: 'Watch', value: 0, color: '#f59e0b' },
        { name: 'Critical', value: 1, color: '#ef4444' },
      ],
      failure_mode_distribution: [{ mode: 'Healthy', count: 1 }],
      fleet_trend: [
        { time: '12/22 10:00', avg_health: 74, min_health: 48 },
        { time: '12/22 11:00', avg_health: 72.4, min_health: 44 },
      ],
      machines: [
        {
          id: 1,
          code: 'CNC-01',
          name: 'Haas VF-4SS CNC Mill',
          machine_type: 'CNC Mill',
          location: 'Bay A',
          manufacturer: 'Haas',
          installed_year: 2022,
          target_failure_mode: 'Tool Wear',
          status: 'HEALTHY',
          health_score: 91.5,
          failure_probability: 0.04,
          failure_probability_pct: 4.0,
          anomaly_score: 0.12,
          is_anomaly: false,
          likely_failure_mode: 'Healthy',
          top_drivers: [],
          recommended_action: 'Continue monitoring.',
          degradation_step: 0,
          baseline: {},
          nominal: {
            air_temp_c: 26,
            process_temp_c: 36.5,
            rpm: 1550,
            torque_nm: 38,
            vibration_mms: 2.3,
            tool_wear_min: 60,
            pressure_bar: 6.2,
          },
          last_reading_at: '2026-12-22T12:00:00Z',
          open_alerts_count: 0,
          sparkline: [{ t: '10:00', health_score: 92, is_anomaly: false }],
        },
        {
          id: 2,
          code: 'CMP-03',
          name: 'Atlas Copco GA55 Compressor',
          machine_type: 'Air Compressor',
          location: 'Utilities',
          manufacturer: 'Atlas Copco',
          installed_year: 2018,
          target_failure_mode: 'Thermal Dissipation',
          status: 'CRITICAL',
          health_score: 38.2,
          failure_probability: 0.89,
          failure_probability_pct: 89.0,
          anomaly_score: 0.82,
          is_anomaly: true,
          likely_failure_mode: 'Thermal Dissipation',
          top_drivers: [
            {
              feature: 'temp_delta_c',
              label: 'Temp Delta',
              unit: '°C',
              value: 6.1,
              baseline_mean: 10.4,
              z_score: -4.2,
              impact: 2.1,
              direction: 'below',
              summary: 'Temp Delta -4.2σ below baseline',
              severity: 'critical',
            },
          ],
          recommended_action: 'Inspect cooling fans.',
          degradation_step: 0,
          baseline: {},
          nominal: {
            air_temp_c: 27,
            process_temp_c: 37.5,
            rpm: 1600,
            torque_nm: 40,
            vibration_mms: 2.8,
            tool_wear_min: 80,
            pressure_bar: 7.0,
          },
          last_reading_at: '2026-12-22T12:00:00Z',
          open_alerts_count: 2,
          sparkline: [{ t: '10:00', health_score: 40, is_anomaly: true }],
        },
      ],
      model_version: 'v20261222-test',
      alert_threshold: 0.5,
    }),
  },
}));

describe('PulseGuard PdM App', () => {
  it('renders fleet overview KPIs and machines', async () => {
    render(<App />);
    await waitFor(() => {
      expect(api.getFleetSummary).toHaveBeenCalled();
      expect(screen.getByText('Fleet Health Overview')).toBeInTheDocument();
      expect(screen.getByText('Haas VF-4SS CNC Mill')).toBeInTheDocument();
      expect(screen.getByText('Atlas Copco GA55 Compressor')).toBeInTheDocument();
      expect(screen.getByText('PulseGuard PdM')).toBeInTheDocument();
    });
  });
});
