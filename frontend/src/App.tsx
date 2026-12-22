import { useEffect, useState } from 'react';
import {
  Activity,
  Bell,
  Brain,
  Gauge,
  LayoutDashboard,
  RefreshCw,
  Sliders,
  Upload,
} from 'lucide-react';
import { api } from './api/client';
import { AlertsAndIngestPage } from './pages/AlertsAndIngestPage';
import { FleetOverviewPage } from './pages/FleetOverviewPage';
import { MachineDetailPage } from './pages/MachineDetailPage';
import { ModelLabPage } from './pages/ModelLabPage';
import { WhatIfPage } from './pages/WhatIfPage';
import type { FleetSummary } from './types/api';

type ViewKey = 'fleet' | 'machine' | 'whatif' | 'modellab' | 'alerts' | 'csv';

const VIEW_META: Record<ViewKey, { title: string; subtitle: string }> = {
  fleet: {
    title: 'Fleet Health Overview',
    subtitle: 'Real-time equipment health scores, anomaly alerts, and sensor telemetry across your plant',
  },
  machine: {
    title: 'Machine Telemetry & Degradation Replay',
    subtitle: 'Multi-sensor time-series with IsolationForest anomaly markers and live 1-click degradation playback',
  },
  whatif: {
    title: 'Live What-If Diagnostics Simulator',
    subtitle: 'Adjust sensor sliders to run instant RandomForest + IsolationForest predictions',
  },
  modellab: {
    title: 'Model Lab & Transparency',
    subtitle: 'Held-out train/test evaluation metrics, threshold tuning, feature importance, and 1-click retraining',
  },
  alerts: {
    title: 'Maintenance Alerts & Work Orders',
    subtitle: 'Deduplicated alert queue with technician workflow, audit trail, and Excel/CSV export',
  },
  csv: {
    title: 'CSV Batch Telemetry Ingestion',
    subtitle: 'Validate industrial CSV files and score hundreds of readings in seconds',
  },
};

export default function App() {
  const [view, setView] = useState<ViewKey>('fleet');
  const [fleet, setFleet] = useState<FleetSummary | null>(null);
  const [selectedMachineId, setSelectedMachineId] = useState<number>(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [steppingId, setSteppingId] = useState<number | null>(null);

  const fetchFleet = async () => {
    try {
      const data = await api.getFleetSummary();
      setFleet(data);
      setError(null);
      if (data.machines.length > 0 && !data.machines.some((m) => m.id === selectedMachineId)) {
        setSelectedMachineId(data.machines[0].id);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Unable to reach PulseGuard PdM API.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchFleet();
  }, []);

  const handleQuickStep = async (machineId: number) => {
    setSteppingId(machineId);
    try {
      await api.simulateStep(machineId, 1);
      await fetchFleet();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'Degradation step failed.');
    } finally {
      setSteppingId(null);
    }
  };

  const navItems: Array<{ key: ViewKey; label: string; icon: typeof LayoutDashboard; badge?: number }> = [
    { key: 'fleet', label: 'Fleet Overview', icon: LayoutDashboard },
    { key: 'machine', label: 'Machine Replay', icon: Gauge },
    { key: 'whatif', label: 'What-If Simulator', icon: Sliders },
    { key: 'modellab', label: 'Model Lab', icon: Brain },
    { key: 'alerts', label: 'Alert Queue', icon: Bell, badge: fleet?.kpis.open_alerts || 0 },
    { key: 'csv', label: 'CSV Ingestion', icon: Upload },
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">
            <Activity size={21} strokeWidth={2.5} />
          </div>
          <div>
            <div className="brand-title">PulseGuard PdM</div>
            <div className="brand-sub">ML Telemetry Suite</div>
          </div>
        </div>

        <nav className="nav-list">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.key}
                className={`nav-item ${view === item.key ? 'active' : ''}`}
                onClick={() => setView(item.key)}
              >
                <Icon size={17} />
                <span>{item.label}</span>
                {item.badge !== undefined && item.badge > 0 && (
                  <span className="nav-badge mono">{item.badge}</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <div className="sidebar-footer-row">
            <span style={{ color: 'var(--text-muted)' }}>Engine</span>
            <span style={{ color: '#6ee7b7', fontWeight: 600 }}>● Online</span>
          </div>
          <div className="sidebar-footer-row">
            <span style={{ color: 'var(--text-muted)' }}>Model</span>
            <span className="mono" style={{ fontSize: 11, color: '#67e8f9' }}>
              {fleet?.model_version || 'loading...'}
            </span>
          </div>
          <div className="sidebar-footer-row">
            <span style={{ color: 'var(--text-muted)' }}>Alert Thr.</span>
            <span className="mono" style={{ fontSize: 11 }}>
              {fleet ? `${(fleet.alert_threshold * 100).toFixed(0)}%` : '—'}
            </span>
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-title">
            <h1>{VIEW_META[view].title}</h1>
            <p>{VIEW_META[view].subtitle}</p>
          </div>
          <div className="topbar-actions">
            {fleet && (
              <span className="badge badge-info mono">
                {fleet.kpis.healthy_count}H · {fleet.kpis.watch_count}W · {fleet.kpis.critical_count}C
              </span>
            )}
            <button className="btn btn-sm" onClick={fetchFleet}>
              <RefreshCw size={13} /> Refresh
            </button>
          </div>
        </header>

        <main className="content">
          {error && <div className="banner banner-error">{error}</div>}

          {loading && !fleet ? (
            <div className="panel empty-state">Connecting to PulseGuard PdM dual-model engine...</div>
          ) : !fleet ? (
            <div className="panel empty-state">
              Could not load telemetry data. Ensure the backend API is running on port 8000.
            </div>
          ) : view === 'fleet' ? (
            <FleetOverviewPage
              fleet={fleet}
              onInspectMachine={(id) => {
                setSelectedMachineId(id);
                setView('machine');
              }}
              onQuickStep={handleQuickStep}
              steppingId={steppingId}
            />
          ) : view === 'machine' ? (
            <MachineDetailPage
              machines={fleet.machines}
              selectedId={selectedMachineId}
              onSelectMachine={setSelectedMachineId}
              onDataChanged={fetchFleet}
            />
          ) : view === 'whatif' ? (
            <WhatIfPage machines={fleet.machines} onDataChanged={fetchFleet} />
          ) : view === 'modellab' ? (
            <ModelLabPage
              onThresholdChanged={() => fetchFleet()}
              onModelRetrained={() => fetchFleet()}
            />
          ) : (
            <AlertsAndIngestPage
              machines={fleet.machines}
              initialTab={view === 'csv' ? 'csv' : 'alerts'}
              onDataChanged={fetchFleet}
            />
          )}
        </main>
      </div>
    </div>
  );
}
