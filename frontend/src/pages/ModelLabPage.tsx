import { useEffect, useState } from 'react';
import { Brain, CheckCircle2, RefreshCw, SlidersHorizontal } from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { api } from '../api/client';
import type { ModelMetrics, ModelRunItem, ThresholdMetric } from '../types/api';

interface ModelLabPageProps {
  onThresholdChanged: (thr: number) => void;
  onModelRetrained: (version: string) => void;
}

export function ModelLabPage({ onThresholdChanged, onModelRetrained }: ModelLabPageProps) {
  const [metrics, setMetrics] = useState<ModelMetrics | null>(null);
  const [runs, setRuns] = useState<ModelRunItem[]>([]);
  const [threshold, setThreshold] = useState<number>(0.5);
  const [algorithm, setAlgorithm] = useState<'random_forest' | 'gradient_boosting'>('random_forest');
  const [nSamples, setNSamples] = useState<number>(4000);
  const [retraining, setRetraining] = useState(false);
  const [savingThr, setSavingThr] = useState(false);
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadAll = async () => {
    const [m, r] = await Promise.all([api.getModelMetrics(), api.getModelRuns()]);
    setMetrics(m);
    setRuns(r);
    setThreshold(m.active_threshold);
  };

  useEffect(() => {
    loadAll().catch((e) => setBanner({ type: 'error', text: e instanceof Error ? e.message : 'Failed to load model metrics.' }));
  }, []);

  // Pick closest precomputed threshold row for instant live tradeoff display
  const activeThrMetric: ThresholdMetric | null = metrics
    ? metrics.threshold_metrics.reduce((best, cur) =>
        Math.abs(cur.threshold - threshold) < Math.abs(best.threshold - threshold) ? cur : best
      )
    : null;

  const handlePersistThreshold = async () => {
    setSavingThr(true);
    setBanner(null);
    try {
      const res = await api.updateThreshold(threshold);
      setBanner({ type: 'success', text: `Active alert probability threshold saved at ${(res.threshold * 100).toFixed(0)}%.` });
      onThresholdChanged(res.threshold);
      await loadAll();
    } catch (e) {
      setBanner({ type: 'error', text: e instanceof Error ? e.message : 'Failed to update threshold.' });
    } finally {
      setSavingThr(false);
    }
  };

  const handleRetrain = async () => {
    setRetraining(true);
    setBanner(null);
    try {
      const seed = Math.floor(Math.random() * 9000) + 100;
      const updated = await api.retrainModel({
        algorithm,
        n_samples: nSamples,
        seed,
        notes: `Manual retrain (${algorithm}, ${nSamples} samples, seed=${seed})`,
      });
      setMetrics(updated);
      setThreshold(updated.active_threshold);
      setBanner({
        type: 'success',
        text: `Trained ${updated.algorithm} (${updated.version}) · ROC-AUC ${updated.roc_auc.toFixed(4)} · F1 ${updated.f1.toFixed(4)}`,
      });
      onModelRetrained(updated.version);
      const r = await api.getModelRuns();
      setRuns(r);
    } catch (e) {
      setBanner({ type: 'error', text: e instanceof Error ? e.message : 'Retrain failed.' });
    } finally {
      setRetraining(false);
    }
  };

  if (!metrics) {
    return <div className="panel empty-state">Loading ML evaluation metrics...</div>;
  }

  const cm = activeThrMetric || { ...metrics.confusion_matrix, precision: metrics.precision, recall: metrics.recall, f1: metrics.f1, accuracy: metrics.accuracy };
  const totalTest = Math.max(1, cm.tn + cm.fp + cm.fn + cm.tp);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      {banner && (
        <div className={`banner banner-${banner.type}`}>
          <CheckCircle2 size={15} />
          <span>{banner.text}</span>
        </div>
      )}

      {/* Active model summary + Retrain controls */}
      <div className="panel">
        <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: 16 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
            <div
              style={{
                width: 44,
                height: 44,
                borderRadius: 12,
                background: 'rgba(167, 139, 250, 0.16)',
                border: '1px solid rgba(167, 139, 250, 0.35)',
                display: 'grid',
                placeItems: 'center',
              }}
            >
              <Brain size={22} color="#c4b5fd" />
            </div>
            <div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <span style={{ fontSize: 16, fontWeight: 700 }}>{metrics.algorithm} + IsolationForest</span>
                <span className="badge badge-info mono">{metrics.version}</span>
              </div>
              <div style={{ fontSize: 12, color: 'var(--text-secondary)', marginTop: 2 }}>
                {metrics.n_train.toLocaleString()} train / {metrics.n_test.toLocaleString()} held-out test samples · Positive rate {(metrics.positive_rate * 100).toFixed(1)}% · Trained {new Date(metrics.trained_at).toLocaleString()}
              </div>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
            <select
              className="select"
              value={algorithm}
              onChange={(e) => setAlgorithm(e.target.value as 'random_forest' | 'gradient_boosting')}
            >
              <option value="random_forest">RandomForestClassifier</option>
              <option value="gradient_boosting">GradientBoostingClassifier</option>
            </select>
            <select className="select" value={nSamples} onChange={(e) => setNSamples(Number(e.target.value))}>
              <option value={2400}>2,400 samples</option>
              <option value={4000}>4,000 samples</option>
              <option value={6000}>6,000 samples</option>
            </select>
            <button className="btn btn-primary btn-sm" onClick={handleRetrain} disabled={retraining}>
              <RefreshCw size={13} className={retraining ? 'spin' : ''} />
              {retraining ? 'Training...' : 'Retrain Model'}
            </button>
          </div>
        </div>
      </div>

      {/* Metrics KPI strip */}
      <div className="kpi-grid">
        <div className="kpi-card">
          <div className="kpi-label">ROC-AUC (Fixed)</div>
          <div className="kpi-value" style={{ color: '#67e8f9' }}>{metrics.roc_auc.toFixed(4)}</div>
          <div className="kpi-foot">Threshold-independent ranking</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Precision @ {(threshold * 100).toFixed(0)}%</div>
          <div className="kpi-value" style={{ color: '#6ee7b7' }}>{(cm.precision * 100).toFixed(1)}%</div>
          <div className="kpi-foot">Low false-alarm rate</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Recall @ {(threshold * 100).toFixed(0)}%</div>
          <div className="kpi-value" style={{ color: '#fcd34d' }}>{(cm.recall * 100).toFixed(1)}%</div>
          <div className="kpi-foot">Failure catch sensitivity</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">F1 Score @ {(threshold * 100).toFixed(0)}%</div>
          <div className="kpi-value" style={{ color: '#c4b5fd' }}>{cm.f1.toFixed(3)}</div>
          <div className="kpi-foot">Harmonic balance</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Accuracy @ {(threshold * 100).toFixed(0)}%</div>
          <div className="kpi-value">{(cm.accuracy * 100).toFixed(1)}%</div>
          <div className="kpi-foot">{metrics.n_test} test predictions</div>
        </div>
      </div>

      {/* Threshold slider + Confusion Matrix + Threshold tradeoff curve */}
      <div className="grid-2">
        <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div className="panel-header" style={{ marginBottom: 0 }}>
            <div>
              <div className="panel-title" style={{ display: 'flex', alignItems: 'center', gap: 7 }}>
                <SlidersHorizontal size={15} color="#06b6d4" /> Alert Threshold & Confusion Matrix
              </div>
              <div className="panel-sub">Tune precision vs. recall tradeoff live on the held-out test set</div>
            </div>
            <button className="btn btn-sm btn-primary" disabled={savingThr} onClick={handlePersistThreshold}>
              {savingThr ? 'Saving...' : 'Apply Globally'}
            </button>
          </div>

          <div className="slider-row">
            <div className="slider-head">
              <span>Failure Alert Probability Threshold</span>
              <span className="mono" style={{ fontWeight: 700, color: '#67e8f9' }}>{(threshold * 100).toFixed(0)}%</span>
            </div>
            <input
              type="range"
              min={0.1}
              max={0.9}
              step={0.05}
              value={threshold}
              onChange={(e) => setThreshold(parseFloat(e.target.value))}
            />
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 10.5, color: 'var(--text-muted)' }}>
              <span>10% (Max Recall · Catch every risk)</span>
              <span>90% (Max Precision · Fewer alerts)</span>
            </div>
          </div>

          <div className="cm-grid">
            <div className="cm-cell cm-good">
              <div style={{ fontSize: 11, color: '#6ee7b7', fontWeight: 600 }}>TRUE NEGATIVE (TN)</div>
              <div className="mono" style={{ fontSize: 28, fontWeight: 700, marginTop: 4 }}>{cm.tn}</div>
              <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>{((cm.tn / totalTest) * 100).toFixed(1)}% of test set</div>
            </div>
            <div className="cm-cell cm-bad">
              <div style={{ fontSize: 11, color: '#fda4af', fontWeight: 600 }}>FALSE POSITIVE (FP)</div>
              <div className="mono" style={{ fontSize: 28, fontWeight: 700, marginTop: 4 }}>{cm.fp}</div>
              <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>False alarm</div>
            </div>
            <div className="cm-cell cm-bad">
              <div style={{ fontSize: 11, color: '#fda4af', fontWeight: 600 }}>FALSE NEGATIVE (FN)</div>
              <div className="mono" style={{ fontSize: 28, fontWeight: 700, marginTop: 4 }}>{cm.fn}</div>
              <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>Missed failure</div>
            </div>
            <div className="cm-cell cm-good">
              <div style={{ fontSize: 11, color: '#6ee7b7', fontWeight: 600 }}>TRUE POSITIVE (TP)</div>
              <div className="mono" style={{ fontSize: 28, fontWeight: 700, marginTop: 4 }}>{cm.tp}</div>
              <div style={{ fontSize: 11, color: 'var(--text-secondary)' }}>Caught failure</div>
            </div>
          </div>

          {/* IsolationForest stats */}
          <div style={{ padding: '12px 14px', borderRadius: 10, background: 'rgba(10,18,33,0.7)', border: '1px solid var(--border)', fontSize: 12 }}>
            <div style={{ fontWeight: 600, marginBottom: 6, color: '#c4b5fd' }}>IsolationForest Unsupervised Separation</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: 8, color: 'var(--text-secondary)' }}>
              <div>Healthy Mean Score: <strong className="mono" style={{ color: '#6ee7b7' }}>{metrics.isolation_stats.healthy_mean_score.toFixed(3)}</strong></div>
              <div>Failure Mean Score: <strong className="mono" style={{ color: '#fda4af' }}>{metrics.isolation_stats.failure_mean_score.toFixed(3)}</strong></div>
              <div>Healthy Flagged Rate: <strong className="mono">{(metrics.isolation_stats.healthy_flagged_rate * 100).toFixed(1)}%</strong></div>
              <div>Failure Flagged Rate: <strong className="mono" style={{ color: '#fcd34d' }}>{(metrics.isolation_stats.failure_flagged_rate * 100).toFixed(1)}%</strong></div>
            </div>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">Precision / Recall / F1 vs. Threshold</div>
              <div className="panel-sub">Vertical line marks your active decision threshold</div>
            </div>
          </div>
          <div style={{ width: '100%', height: 220 }}>
            <ResponsiveContainer>
              <LineChart data={metrics.threshold_metrics} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                <XAxis dataKey="threshold" tick={{ fill: '#64748b', fontSize: 11 }} tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`} />
                <YAxis domain={[0, 1]} tick={{ fill: '#64748b', fontSize: 11 }} />
                <Tooltip contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8, fontSize: 12 }} />
                <ReferenceLine x={activeThrMetric?.threshold} stroke="#06b6d4" strokeWidth={2} strokeDasharray="4 3" />
                <Line type="monotone" dataKey="precision" name="Precision" stroke="#10b981" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="recall" name="Recall" stroke="#f59e0b" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="f1" name="F1 Score" stroke="#a78bfa" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>

          <div className="panel-header" style={{ marginTop: 18, marginBottom: 8 }}>
            <div>
              <div className="panel-title">ROC Curve (AUC {metrics.roc_auc.toFixed(4)})</div>
            </div>
          </div>
          <div style={{ width: '100%', height: 155 }}>
            <ResponsiveContainer>
              <AreaChart data={metrics.roc_curve} margin={{ top: 4, right: 12, left: -14, bottom: 0 }}>
                <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                <XAxis dataKey="x" type="number" domain={[0, 1]} tick={{ fill: '#64748b', fontSize: 10 }} />
                <YAxis domain={[0, 1]} tick={{ fill: '#64748b', fontSize: 10 }} />
                <Tooltip contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8, fontSize: 12 }} />
                <Area type="monotone" dataKey="y" name="TPR" stroke="#06b6d4" strokeWidth={2} fill="rgba(6,182,212,0.16)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Feature Importance & Failure Mode Breakdown */}
      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <div>
              <div className="panel-title">Feature Importance (13 Features)</div>
              <div className="panel-sub">Cyan = raw sensors · Violet = engineered physics features</div>
            </div>
          </div>
          <div style={{ width: '100%', height: 340 }}>
            <ResponsiveContainer>
              <BarChart
                data={metrics.feature_importance}
                layout="vertical"
                margin={{ top: 4, right: 18, left: 20, bottom: 4 }}
              >
                <CartesianGrid stroke="rgba(148,163,184,0.1)" strokeDasharray="3 3" />
                <XAxis type="number" tick={{ fill: '#64748b', fontSize: 11 }} />
                <YAxis type="category" dataKey="label" width={120} tick={{ fill: '#cbd5e1', fontSize: 11 }} />
                <Tooltip contentStyle={{ background: '#0b1222', border: '1px solid rgba(148,163,184,0.25)', borderRadius: 8, fontSize: 12 }} />
                <Bar dataKey="importance" name="Importance" radius={[0, 4, 4, 0]}>
                  {metrics.feature_importance.map((fi) => (
                    <Cell key={fi.feature} fill={fi.kind === 'engineered' ? '#a78bfa' : '#06b6d4'} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="panel" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <div>
            <div className="panel-title">Multi-Class Failure Mode Performance</div>
            <div className="panel-sub" style={{ marginBottom: 12 }}>Dedicated RandomForest failure mode classifier</div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Failure Mode</th>
                    <th>Precision</th>
                    <th>Recall</th>
                    <th>F1</th>
                    <th>Support</th>
                  </tr>
                </thead>
                <tbody>
                  {metrics.failure_mode_metrics.map((fm) => (
                    <tr key={fm.mode}>
                      <td style={{ fontWeight: 600 }}>{fm.mode}</td>
                      <td className="mono">{(fm.precision * 100).toFixed(1)}%</td>
                      <td className="mono">{(fm.recall * 100).toFixed(1)}%</td>
                      <td className="mono" style={{ color: '#6ee7b7' }}>{fm.f1.toFixed(3)}</td>
                      <td className="mono" style={{ color: 'var(--text-secondary)' }}>{fm.support}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div>
            <div className="panel-title" style={{ marginBottom: 8 }}>Model Version History</div>
            <div className="table-wrap" style={{ maxHeight: 165, overflowY: 'auto' }}>
              <table>
                <thead>
                  <tr>
                    <th>Version</th>
                    <th>Algorithm</th>
                    <th>AUC</th>
                    <th>F1</th>
                    <th>State</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((r) => (
                    <tr key={r.id}>
                      <td className="mono" style={{ fontSize: 11.5 }}>{r.version}</td>
                      <td style={{ fontSize: 12 }}>{r.algorithm.replace('Classifier', '')}</td>
                      <td className="mono">{r.roc_auc.toFixed(3)}</td>
                      <td className="mono">{r.f1.toFixed(3)}</td>
                      <td>
                        <span className={`badge ${r.is_active ? 'badge-healthy' : 'badge-neutral'}`}>
                          {r.is_active ? 'Active' : 'Archived'}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
