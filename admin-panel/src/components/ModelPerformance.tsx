import { useState } from 'react';
import { ErrorBox, useData } from './ui';
import { api } from '../lib/api';
import { formatDateTime } from '../lib/format';

/** One model's card from GET /admin/ml (recommendation or scoring service /ml/status). */
export interface LiveModel {
  version?: string;
  trained_at?: string;
  label_source?: string;
  rows?: number;
  real_training_rows?: number | null;
  real_rows?: number | null;
  metrics?: Record<string, number>;
  real_holdout?: Record<string, number> | null;
}

export interface MlService {
  up?: boolean;
  live_model?: LiveModel | null;
  learned_ranking_enabled?: boolean;
  weights?: Record<string, number>;
  auto_retrain_every_hours?: number;
  retrain_running?: boolean;
  history?: { at: string; version?: string; status: string; reason?: string }[];
}

/** What shoppers said about their try-ons (GET /admin/ml "tryon"; 22 Nov 2026). */
export interface TryOnFeedback {
  up?: boolean;
  ratings?: number;
  average?: number | null;
  problems?: Record<string, number>;
  consented?: number;
  ready_for_training?: number;
  hard_cases?: number;
}

export interface MlStatus {
  recommendation?: MlService;
  scoring?: MlService;
  tryon?: TryOnFeedback;
}

const PROBLEM_LABELS: Record<string, string> = {
  face: 'face changed', body: 'body or pose changed', garment: 'garment wrong', colour: 'wrong colour',
  background: 'picture broken', blurry: 'blurry',
};

/** The try-on feedback lines (pure: tested in modelPerformance.test.ts). */
export function tryOnLines(t: TryOnFeedback | undefined): [string, string][] {
  if (!t || t.up === false) return [];
  const n = t.ratings ?? 0;
  const problems = Object.entries(t.problems ?? {})
    .filter(([, c]) => c > 0)
    .sort((a, b) => b[1] - a[1])
    .map(([k, c]) => `${PROBLEM_LABELS[k] ?? k} ${c}`)
    .join(' · ');
  return [
    ['Ratings', n ? `${n}, average ${(t.average ?? 0).toFixed(2)} / 5` : 'none yet'],
    ['Problems reported', problems || '—'],
    ['Shared to learn from', `${t.consented ?? 0} (${t.ready_for_training ?? 0} good enough to train on, ${t.hard_cases ?? 0} hard cases)`],
  ];
}

const pct = (v: number | undefined) => (typeof v === 'number' ? `${(v * 100).toFixed(1)}%` : '—');
const num = (v: number | undefined, digits = 3) => (typeof v === 'number' ? v.toFixed(digits) : '—');

/** The model lines to show for a status (pure: tested in modelPerformance.test.ts). */
export function modelLines(ml: MlStatus): { recommendation: [string, string][]; look: [string, string][] } {
  const r = ml.recommendation?.live_model?.metrics ?? {};
  const s = ml.scoring?.live_model?.metrics ?? {};
  return {
    recommendation: [
      ['Ranking quality (NDCG@10)', `${num(r.ndcg10_lightgbm)} vs ${num(r.ndcg10_rules_only)} rules only`],
      ['Second-opinion accuracy', pct(r.validator_accuracy)],
      ['Second-opinion AUC', num(r.validator_auc)],
      ['Ranker / validator agree', pct(r.ranker_validator_agreement)],
      ['Good-match rate', pct(r.good_match_rate)],
    ],
    look: [
      ['Error (MAE, points)', num(s.valid_mae, 2)],
      ['Fit (R²)', num(s.valid_r2, 3)],
      ['Formula weights', Object.entries(ml.scoring?.weights ?? {}).map(([k, v]) => `${k} ${v.toFixed(2)}`).join(' · ') || '—'],
    ],
  };
}

function RetrainButton({ target, running, onDone }: { target: 'recommendation' | 'scoring'; running?: boolean; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const start = async () => {
    setBusy(true);
    try {
      const r = await api<{ started: boolean }>('/admin/ml/retrain', { method: 'POST', body: { target } });
      setNote(r.started ? 'Retraining started. The new model goes live only if it is at least as good.' : 'Already retraining.');
      onDone();
    } catch (e) {
      setNote((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="small" style={{ marginTop: 6 }}>
      <button className="btn btn-sm" disabled={busy || running} onClick={start}>{running ? 'Retraining…' : 'Retrain now'}</button>
      {note && <span className="muted" style={{ marginLeft: 8 }}>{note}</span>}
    </div>
  );
}

function ModelBlock({ title, service, lines, target, onReload }: {
  title: string; service?: MlService; lines: [string, string][]; target: 'recommendation' | 'scoring'; onReload: () => void;
}) {
  const m = service?.live_model;
  const last = service?.history?.[service.history.length - 1];
  if (!service || service.up === false) return <p className="muted">{title}: service not reachable.</p>;
  if (!m) return <p className="muted">{title}: no trained model loaded.</p>;
  const real = m.real_training_rows ?? m.real_rows;
  return (
    <div>
      <h3 style={{ margin: '0 0 6px' }}>{title}</h3>
      <p className="small muted" style={{ margin: '0 0 8px' }}>
        Version {m.version ?? '—'}{m.trained_at ? `, trained ${formatDateTime(m.trained_at)}` : ''} ·{' '}
        {real ? `${real} real user examples` : `trained on ${m.label_source ?? 'generated labels'} (no real feedback yet)`}
      </p>
      <dl className="drawer-grid" style={{ marginTop: 0 }}>
        {lines.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        {last && <div><dt>Last retraining</dt><dd>{last.status}{last.reason ? ` (${last.reason})` : ''}</dd></div>}
      </dl>
      <RetrainButton target={target} running={service.retrain_running} onDone={onReload} />
    </div>
  );
}

/** SFR-041 "model performance indicators": the live AI models and how well they do on held-out data. */
export function ModelPerformance() {
  const { data, error, reload } = useData(() => api<MlStatus>('/admin/ml'), []);
  if (error) return <ErrorBox message={error} onRetry={reload} />;
  if (!data) return <p className="muted">Loading model status…</p>;
  const lines = modelLines(data);
  return (
    <div className="stack" style={{ gap: 14 }}>
      <ModelBlock title="Outfit ranking (LightGBM + Random Forest)" service={data.recommendation} lines={lines.recommendation}
        target="recommendation" onReload={reload} />
      <ModelBlock title="Look score (Random Forest)" service={data.scoring} lines={lines.look} target="scoring" onReload={reload} />
      <div>
        <h3 style={{ margin: '0 0 6px' }}>Virtual try-on (IDM-VTON + LoRA)</h3>
        {data.tryon?.up === false ? <p className="muted">Try-on ratings could not be read.</p> : (
          <>
            <dl className="drawer-grid" style={{ marginTop: 0 }}>
              {tryOnLines(data.tryon).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
            </dl>
            <p className="small muted" style={{ margin: '6px 0 0' }}>
              Retraining the try-on model needs a GPU: build the pack with{' '}
              <code>python -m services.tryon.lora.feedback_pack</code> and follow its steps (backend/services/tryon/lora/README.md).
            </p>
          </>
        )}
      </div>
    </div>
  );
}
