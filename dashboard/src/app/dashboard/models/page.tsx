'use client';

import React, { useEffect, useState, useCallback } from 'react';
import Link from 'next/link';
import {
  Cpu,
  Network,
  Bot,
  RefreshCw,
  TrendingUp,
  TrendingDown,
  Target,
  BarChart3,
  Zap,
  AlertCircle,
  CheckCircle2,
  Play,
  Layers,
  Brain,
  Gamepad2,
  Activity,
  GitBranch,
  Globe,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import { APPROVED_DATASET_ID, APPROVED_SYMBOL, APPROVED_TIMEFRAME } from '@/lib/training-dataset';

const API = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:9000';

interface ModelPerformance {
  model_type: string;
  model_name: string;
  is_fitted: boolean;
  total_trades: number;
  win_rate: number;
  profit_factor: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  max_drawdown: number;
  total_return: number;
  avg_rr: number;
  avg_win_pips: number;
  avg_loss_pips: number;
  expectancy: number;
  train_samples: number;
  last_trained: string;
  training_time_sec: number;
  metrics_source?: string;
  backtest_metrics?: {
    source?: string;
    total_trades?: number;
    win_rate?: number;
    profit_factor?: number;
    sharpe_ratio?: number;
  } | null;
  equity_curve: number[];
  recent_signals: Array<{
    direction: string;
    confidence: number;
    sl_pips: number;
    tp_pips: number;
    symbol: string;
    timestamp: string;
    reasoning: string;
  }>;
}

interface AllTraders {
  ml?: { model_type: string; model_name: string; is_fitted: boolean; performance: ModelPerformance };
  dl?: { model_type: string; model_name: string; is_fitted: boolean; performance: ModelPerformance };
  rl?: { model_type: string; model_name: string; is_fitted: boolean; performance: ModelPerformance };
  training_in_progress?: Record<string, boolean>;
}

const TABS = [
  { id: 'ml', label: 'ML', icon: Cpu, color: '#00f5ff', desc: 'XGBoost + LightGBM' },
  { id: 'dl', label: 'DL', icon: Network, color: '#bf40ff', desc: 'Transformer Encoder' },
  { id: 'rl', label: 'RL', icon: Bot, color: '#39ff14', desc: 'PPO Agent' },
  { id: 'hmm', label: 'HMM', icon: GitBranch, color: '#ff9500', desc: 'Regime Detector' },
  { id: 'lstm', label: 'LSTM', icon: Layers, color: '#ff3d81', desc: 'Sequence Attention' },
  { id: 'sentiment', label: 'Sentiment', icon: Activity, color: '#ffcc00', desc: 'News / FinBERT' },
] as const;

type TabId = (typeof TABS)[number]['id'];

function MetricCard({ label, value, format = 'number', positive, color }: {
  label: string; value: number | null; format?: 'number' | 'pct' | 'ratio' | 'pips';
  positive?: boolean; color?: string;
}) {
  // F-profit_factor (2026-12-04): profit_factor قد يأتي null من الـ API
  // (المعنى: نسبة غير معرَّفة — لا خسائر). null.toFixed() يرمي استثناءً
  // فينهار المكوّن كاملاً في Next.js. نعرض "—" بدل رقم مخترع.
  const formatted = value === null || value === undefined ? '—'
    : format === 'pct' ? `${(value * 100).toFixed(1)}%`
    : format === 'ratio' ? value.toFixed(2)
    : format === 'pips' ? `${value.toFixed(1)}`
    : value.toFixed(0);
  return (
    <div className="flex flex-col gap-0.5 p-2.5 rounded-lg bg-bg-card border border-border-primary/20">
      <span className="text-[9px] text-text-muted font-mono uppercase">{label}</span>
      <span className={cn('text-base font-mono font-bold',
        positive === undefined ? 'text-text-primary' : positive ? 'text-neon-green' : 'text-neon-red'
      )} style={color ? { color } : undefined}>
        {formatted}
      </span>
    </div>
  );
}

function MiniEquityChart({ data, color = '#00f5ff' }: { data: number[]; color?: string }) {
  if (!data || data.length < 2) return <div className="text-[10px] text-text-muted text-center py-4">No equity data</div>;
  const min = Math.min(...data);
  const max = Math.max(...data);
  const range = max - min || 1;
  const w = 400; const h = 80;
  const points = data.map((v, i) => `${(i / (data.length - 1)) * w},${h - ((v - min) / range) * h}`);
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-20">
      <polyline points={points.join(' ')} fill="none" stroke={color} strokeWidth="1.5" strokeLinejoin="round" />
      <polyline points={`0,${h} ${points.join(' ')} ${w},${h}`} fill={`${color}15`} stroke="none" />
    </svg>
  );
}

function AuxTrainButton({ modelType }: { modelType: 'hmm' | 'lstm' }) {
  // 2026-12-06: لا يوجد مسار تدريب مُمرَّر عبر البوابة لهذين النوعين
  // (HMM retrain معطّل في P0؛ LSTM يُدرَّب عبر scripts/train_lstm.py).
  // الزر كان يرسل POST فيفشل دائمًا بـ400 — الآن معطّل صراحةً مع السبب.
  const reason = modelType === 'hmm'
    ? 'HMM retrain disabled in P0 — no gated training path'
    : 'No gated LSTM training endpoint — use scripts/train_lstm.py';
  return (
    <span className="flex items-center gap-2">
      <button
        disabled
        title={reason}
        className="rounded border border-border-accent px-2 py-1 text-[10px] text-neon-cyan opacity-50 cursor-not-allowed"
      >
        Train {modelType.toUpperCase()} (unavailable)
      </button>
      <span className="text-[9px] text-text-muted">{reason}</span>
    </span>
  );
}

function ModelPanel({ perf, accentColor, modelKey, training, onTrain }: {
  perf: ModelPerformance | null;
  accentColor: string;
  modelKey: string;
  training: boolean;
  onTrain: () => void;
}) {
  if (!perf) return (
    <div className="flex items-center justify-center py-12 text-text-muted text-xs gap-2">
      <AlertCircle className="h-4 w-4" /> No data for {modelKey.toUpperCase()} model
    </div>
  );

  return (
    <div className="space-y-3">
      {/* Status + Train button */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-[10px] font-mono text-text-muted bg-bg-card px-2 py-0.5 rounded border border-border-primary/20">
          {perf.model_name}
        </span>
        {perf.is_fitted ? (
          <span className="flex items-center gap-1 text-[10px] text-neon-green">
            <CheckCircle2 className="h-3 w-3" /> Trained
          </span>
        ) : (
          <span className="flex items-center gap-1 text-[10px] text-neon-gold">
            <AlertCircle className="h-3 w-3" /> Not Trained
          </span>
        )}
        {perf.metrics_source === 'live_account' && (
          <span
            className="flex items-center gap-1 text-[10px] text-neon-green bg-bg-card px-2 py-0.5 rounded border border-neon-green/30"
            title="Closed demo-account trades tagged for this model AND closed after its last training — not training/backtest results."
          >
            <CheckCircle2 className="h-3 w-3" /> Trades since training
          </span>
        )}
        {perf.metrics_source === 'unavailable' && (
          <span
            className="flex items-center gap-1 text-[10px] text-neon-gold bg-bg-card px-2 py-0.5 rounded border border-neon-gold/30"
            title="Trade history could not be read; metrics are zero, not cached backtest values."
          >
            <AlertCircle className="h-3 w-3" /> No trade data
          </span>
        )}
        <div className="flex-1" />
        <button
          onClick={onTrain}
          disabled={training}
          className="flex items-center gap-1 px-2.5 py-1 rounded text-[10px] font-medium border transition-all disabled:opacity-50"
          style={{ borderColor: `${accentColor}40`, color: accentColor }}
        >
          {training ? <RefreshCw className="h-3 w-3 animate-spin" /> : <Play className="h-3 w-3" />}
          {training ? 'Training...' : 'Train'}
        </button>
      </div>

      {/* Source caption + Metrics Grid — البطاقات العلوية من حساب الديمو الحي،
          لا من الباكتيست. الباكتيست يظهر موسومًا وحده في Details أدناه. */}
      <div className="text-[9px] text-text-muted font-mono">
        Headline = live DEMO-account trades since training (n={perf.total_trades}) · source: {perf.metrics_source ?? 'live_account'} — not a backtest.
        The “Held-out test” line in Details is the simulation from training time.
      </div>
      <div className="grid grid-cols-3 sm:grid-cols-6 gap-1.5">
        <MetricCard label="Win Rate" value={perf.total_trades > 0 ? perf.win_rate : null} format="pct" positive={perf.total_trades > 0 ? perf.win_rate > 0.5 : undefined} />
        <MetricCard label="PF" value={perf.total_trades > 0 ? perf.profit_factor : null} format="ratio" positive={perf.total_trades > 0 ? perf.profit_factor > 1 : undefined} />
        <MetricCard label="Sharpe" value={perf.total_trades >= 2 ? perf.sharpe_ratio : null} format="ratio" positive={perf.total_trades >= 2 ? perf.sharpe_ratio > 0 : undefined} />
        <MetricCard label="Max DD" value={perf.total_trades > 0 ? perf.max_drawdown : null} format="pct" positive={perf.total_trades > 0 ? perf.max_drawdown > -0.1 : undefined} />
        <MetricCard label="Avg RR" value={perf.total_trades > 0 ? perf.avg_rr : null} format="ratio" positive={perf.total_trades > 0 ? perf.avg_rr > 1 : undefined} />
        <MetricCard label="Trades" value={perf.total_trades} />
      </div>

      {/* Equity + Details */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-2">
        <div className="rounded-lg border border-border-primary/20 bg-bg-primary p-2.5">
          <div className="flex items-center gap-2 mb-1.5">
            <TrendingUp className="h-3 w-3" style={{ color: accentColor }} />
            <span className="text-[10px] font-mono font-semibold text-text-secondary">Equity Curve</span>
            <span className="text-[9px] text-text-muted ml-auto">
              Return: {(perf.total_return * 100).toFixed(2)}%
            </span>
          </div>
          <MiniEquityChart data={perf.equity_curve} color={accentColor} />
        </div>

        <div className="rounded-lg border border-border-primary/20 bg-bg-primary p-2.5">
          <div className="flex items-center gap-2 mb-1.5">
            <Brain className="h-3 w-3" style={{ color: accentColor }} />
            <span className="text-[10px] font-mono font-semibold text-text-secondary">Details</span>
          </div>
          <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[10px] font-mono">
            <div className="flex justify-between"><span className="text-text-muted">Samples</span><span style={{ color: accentColor }}>{perf.train_samples.toLocaleString()}</span></div>
            <div className="flex justify-between"><span className="text-text-muted">Train Time</span><span className="text-text-primary">{perf.training_time_sec.toFixed(1)}s</span></div>
            <div className="flex justify-between"><span className="text-text-muted">Avg Win</span><span className="text-neon-green">{perf.avg_win_pips.toFixed(1)}p</span></div>
            <div className="flex justify-between"><span className="text-text-muted">Avg Loss</span><span className="text-neon-red">{perf.avg_loss_pips.toFixed(1)}p</span></div>
            <div className="flex justify-between"><span className="text-text-muted">Expectancy $/trade</span><span className={perf.expectancy > 0 ? 'text-neon-green' : 'text-neon-red'}>{perf.total_trades > 0 ? `$${perf.expectancy.toFixed(2)}` : '—'}</span></div>
            <div className="flex justify-between"><span className="text-text-muted">Sortino</span><span className={perf.sortino_ratio > 0 ? 'text-neon-cyan' : 'text-text-muted'}>{perf.total_trades >= 2 ? perf.sortino_ratio.toFixed(2) : '—'}</span></div>
            <div className="col-span-2 flex justify-between"><span className="text-text-muted">Last Trained</span><span className="text-text-secondary" dir="ltr">{perf.last_trained ? new Date(perf.last_trained).toISOString().slice(0, 16).replace('T', ' ') : 'Never'}</span></div>
            {perf.backtest_metrics && (
              <div className="col-span-2 flex justify-between border-t border-border-primary/20 pt-1 mt-1">
                <span className="text-text-muted">Held-out test ({perf.backtest_metrics.source ?? 'backtest'})</span>
                {(perf.backtest_metrics.total_trades ?? 0) > 0 ? (
                  <span className="text-neon-cyan">
                    WR {(Number(perf.backtest_metrics.win_rate ?? 0) * 100).toFixed(2)}% · PF {(perf.backtest_metrics.profit_factor ?? 0).toFixed(2)} · {(perf.backtest_metrics.total_trades ?? 0).toLocaleString()} sim trades
                  </span>
                ) : (
                  <span className="text-text-muted">no held-out backtest (0 sim trades)</span>
                )}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Recent Signals */}
      <div className="rounded-lg border border-border-primary/20 bg-bg-primary p-2.5">
        <div className="flex items-center gap-2 mb-1.5">
          <Zap className="h-3 w-3 text-neon-gold" />
          <span className="text-[10px] font-mono font-semibold text-text-secondary">Recent Signals</span>
          <span className="text-[9px] text-text-muted ml-auto">{perf.recent_signals?.length ?? 0}</span>
        </div>
        <div className="max-h-[200px] overflow-y-auto scrollbar-hide">
          {(!perf.recent_signals || perf.recent_signals.length === 0) ? (
            <div className="text-[10px] text-text-muted text-center py-3">No signals yet</div>
          ) : (
            <table className="w-full text-[9px] font-mono table-fixed">
              <thead>
                <tr className="text-text-muted border-b border-border-primary/10">
                  <th className="text-left w-[40px] py-1">Dir</th>
                  <th className="text-left w-[60px] py-1">Symbol</th>
                  <th className="text-right w-[40px] py-1">Conf</th>
                  <th className="text-right w-[32px] py-1">SL</th>
                  <th className="text-right w-[32px] py-1">TP</th>
                  <th className="text-left py-1">Reasoning</th>
                  <th className="text-right w-[56px] py-1">Time</th>
                </tr>
              </thead>
              <tbody>
                {perf.recent_signals.map((sig, i) => (
                  <tr key={i} className="border-b border-border-primary/5">
                    <td className={cn('py-1 font-bold', sig.direction === 'BUY' ? 'text-neon-green' : sig.direction === 'SELL' ? 'text-neon-red' : 'text-text-muted')}>
                      {sig.direction}
                    </td>
                    <td className="py-1 text-neon-cyan">{sig.symbol}</td>
                    <td className="py-1 text-right text-text-secondary">{sig.confidence.toFixed(2)}</td>
                    <td className="py-1 text-right text-neon-red/70">{sig.sl_pips.toFixed(0)}</td>
                    <td className="py-1 text-right text-neon-green/70">{sig.tp_pips.toFixed(0)}</td>
                    <td className="py-1 text-text-muted truncate">{sig.reasoning?.slice(0, 60)}</td>
                    <td className="py-1 text-right text-text-muted" dir="ltr">{sig.timestamp ? new Date(sig.timestamp).toISOString().slice(0, 19).replace('T', ' ') : ''}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}

function HMMPanel() {
  const [regime, setRegime] = useState<Record<string, unknown> | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchRegime = async () => {
      try {
        const res = await fetch(`${API}/api/regime/current`);
        if (res.ok) {
          const data = await res.json();
          if (data && !data.error) setRegime(data);
        }
      } catch {/* silent */}
      setLoading(false);
    };
    fetchRegime();
    const id = setInterval(fetchRegime, 15000);
    return () => clearInterval(id);
  }, []);

  const states = ['TRENDING_UP', 'TRENDING_DOWN', 'RANGING', 'HIGH_VOLATILITY'];
  const stateColors: Record<string, string> = {
    TRENDING_UP: '#39ff14', TRENDING_DOWN: '#ff2255',
    RANGING: '#ffcc00', HIGH_VOLATILITY: '#bf40ff',
  };

  const currentState = String(regime?.regime ?? regime?.hmm_regime ?? 'UNKNOWN');
  const confidence = Number(regime?.hmm_confidence ?? 0);
  const probs = (regime?.hmm_state_probs ?? {}) as Record<string, number>;

  const nodePositions: Record<string, { x: number; y: number }> = {
    TRENDING_UP: { x: 160, y: 40 },
    TRENDING_DOWN: { x: 320, y: 40 },
    RANGING: { x: 100, y: 140 },
    HIGH_VOLATILITY: { x: 380, y: 140 },
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <span className="text-[10px] font-mono text-text-muted">Hidden Markov Model — 4-state Regime Detection</span>
        {loading && <RefreshCw className="h-3 w-3 animate-spin text-text-muted" />}
        <div className="flex-1" />
        <AuxTrainButton modelType="hmm" />
      </div>

      {/* Current regime */}
      <div className="flex items-center gap-3">
        <div className="flex items-center gap-2 px-3 py-2 rounded-lg border" style={{ borderColor: `${stateColors[currentState] ?? '#666'}40`, backgroundColor: `${stateColors[currentState] ?? '#666'}10` }}>
          <span className="h-2 w-2 rounded-full animate-pulse" style={{ backgroundColor: stateColors[currentState] ?? '#666' }} />
          <span className="text-sm font-mono font-bold" style={{ color: stateColors[currentState] ?? '#aaa' }}>
            {currentState.replace(/_/g, ' ')}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <span className="text-[10px] text-text-muted font-mono">Confidence</span>
          <div className="h-2 w-24 rounded-full bg-bg-tertiary overflow-hidden">
            <div className="h-full rounded-full" style={{ width: `${confidence * 100}%`, backgroundColor: stateColors[currentState] ?? '#666' }} />
          </div>
          <span className="text-[10px] font-mono font-bold" style={{ color: stateColors[currentState] ?? '#aaa' }}>
            {(confidence * 100).toFixed(0)}%
          </span>
        </div>
      </div>

      {/* SVG State Transition Graph */}
      <div className="rounded-lg border border-border-primary/20 bg-bg-primary p-3">
        <span className="text-[10px] font-mono text-text-muted uppercase mb-2 block">State Transition Graph</span>
        <svg viewBox="0 0 480 190" className="w-full max-w-lg">
          <defs>
            <marker id="arrowhead" markerWidth="8" markerHeight="6" refX="7" refY="3" orient="auto">
              <polygon points="0 0, 8 3, 0 6" fill="#555" />
            </marker>
          </defs>
          {/* Edges between states */}
          {states.map((from, fi) =>
            states.filter(to => to !== from).map((to, ti) => {
              const f = nodePositions[from];
              const t = nodePositions[to];
              const mx = (f.x + t.x) / 2;
              const my = (f.y + t.y) / 2;
              const dx = t.x - f.x;
              const dy = t.y - f.y;
              const len = Math.sqrt(dx * dx + dy * dy);
              const ox = -dy / len * 8;
              const oy = dx / len * 8;
              return (
                <line
                  key={`${from}-${to}`}
                  x1={f.x + dx / len * 28} y1={f.y + dy / len * 28}
                  x2={t.x - dx / len * 28} y2={t.y - dy / len * 28}
                  stroke="#333" strokeWidth="0.8" markerEnd="url(#arrowhead)" opacity={0.3}
                />
              );
            })
          )}
          {/* Nodes */}
          {states.map((state) => {
            const pos = nodePositions[state];
            const isCurrent = state === currentState;
            const prob = probs[state] ?? 0;
            return (
              <g key={state}>
                <circle
                  cx={pos.x} cy={pos.y} r={isCurrent ? 26 : 22}
                  fill={isCurrent ? `${stateColors[state]}20` : '#111'}
                  stroke={stateColors[state]}
                  strokeWidth={isCurrent ? 2 : 0.8}
                  opacity={isCurrent ? 1 : 0.5}
                />
                {isCurrent && (
                  <circle cx={pos.x} cy={pos.y} r={28} fill="none" stroke={stateColors[state]} strokeWidth="0.5" opacity={0.4}>
                    <animate attributeName="r" from="26" to="34" dur="2s" repeatCount="indefinite" />
                    <animate attributeName="opacity" from="0.4" to="0" dur="2s" repeatCount="indefinite" />
                  </circle>
                )}
                <text x={pos.x} y={pos.y - 4} textAnchor="middle" fill={stateColors[state]} fontSize="7" fontFamily="monospace" fontWeight="bold">
                  {state.replace('_', ' ').replace('TRENDING ', '').replace('HIGH_', 'HI-')}
                </text>
                <text x={pos.x} y={pos.y + 8} textAnchor="middle" fill="#888" fontSize="7" fontFamily="monospace">
                  {(prob * 100).toFixed(0)}%
                </text>
              </g>
            );
          })}
        </svg>
      </div>

      {/* State Probabilities */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-1.5">
        {states.map((state) => {
          const prob = probs[state] ?? 0;
          const isCurrent = state === currentState;
          return (
            <div key={state} className={cn(
              'rounded-lg border p-2',
              isCurrent ? 'border-opacity-40' : 'border-border-primary/15'
            )} style={isCurrent ? { borderColor: stateColors[state] } : undefined}>
              <div className="flex items-center gap-1.5 mb-1">
                <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: stateColors[state] }} />
                <span className="text-[9px] font-mono text-text-muted uppercase">{state.replace(/_/g, ' ')}</span>
              </div>
              <div className="h-1.5 rounded-full bg-bg-tertiary overflow-hidden">
                <div className="h-full rounded-full transition-all" style={{ width: `${prob * 100}%`, backgroundColor: stateColors[state] }} />
              </div>
              <span className="text-[10px] font-mono font-bold mt-0.5 block" style={{ color: stateColors[state] }}>
                {(prob * 100).toFixed(1)}%
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

interface LstmStatus {
  symbol: string;
  model_path: string;
  fitted: boolean;
  hparams: Record<string, number>;
  train_metrics: Record<string, number>;
  seq_len: number;
  input_features: number;
  latest_signal: { direction: string; probability: number; scored_at: string } | null;
}

interface SentimentStatus {
  symbol: string;
  configured: boolean;
  reason: string;
  latest_scores: Record<string, number> | null;
}

function LstmPanel() {
  const [st, setSt] = useState<LstmStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [err, setErr] = useState('');

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/ml/ensemble/lstm`);
      if (res.ok) { setSt(await res.json()); setErr(''); }
      else setErr(`HTTP ${res.status}`);
    } catch { setErr('unreachable'); }
    setLoading(false);
  }, []);

  useEffect(() => {
    load();
    const id = setInterval(load, 15000);
    return () => clearInterval(id);
  }, [load]);

  if (loading) return <div className="flex items-center justify-center py-12 text-text-muted text-xs"><RefreshCw className="h-4 w-4 animate-spin mr-2" />Loading LSTM status…</div>;
  if (!st?.fitted) return (
    <div className="flex items-center justify-center py-12 text-text-muted text-xs gap-2">
      <AlertCircle className="h-4 w-4" /> LSTM model not fitted — train it via scripts/train_lstm.py
    </div>
  );

  const sig = st.latest_signal;
  const dirColor = sig?.direction === 'UP' ? '#39ff14' : '#ff2255';
  const hp = st.hparams;

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-[10px] font-mono text-text-muted bg-bg-card px-2 py-0.5 rounded border border-border-primary/20" dir="ltr">
          {st.model_path}
        </span>
        <span className="flex items-center gap-1 text-[10px] text-neon-green">
          <CheckCircle2 className="h-3 w-3" /> Fitted · {st.input_features} features · seq {st.seq_len}
        </span>
        <div className="flex-1" />
        <AuxTrainButton modelType="lstm" />
        <button onClick={load} className="text-text-muted hover:text-text-secondary p-1">
          <RefreshCw className={cn('h-3.5 w-3.5', loading && 'animate-spin')} />
        </button>
      </div>
      {err && <div className="text-[10px] text-neon-red">live refresh: {err} — showing last known state</div>}

      {/* Live signal */}
      <div className="rounded-lg border p-3" style={{ borderColor: `${dirColor}40`, backgroundColor: `${dirColor}0d` }}>
        <div className="flex items-center gap-3">
          {sig?.direction === 'UP' ? <TrendingUp className="h-5 w-5" style={{ color: dirColor }} /> : <TrendingDown className="h-5 w-5" style={{ color: dirColor }} />}
          <div>
            <p className="text-[9px] font-mono text-text-muted uppercase">Latest Live Signal (ensemble path)</p>
            <p className="text-lg font-mono font-bold" style={{ color: dirColor }}>
              {sig?.direction ?? 'NO DATA'}
              {sig && <span className="text-xs ml-2">p_up={(sig.probability * 100).toFixed(1)}%</span>}
            </p>
          </div>
          <span className="ml-auto text-[9px] text-text-muted font-mono">{sig?.scored_at ?? ''}</span>
        </div>
        {!sig && <p className="text-[10px] text-text-muted mt-1">Waiting for ≥{st.seq_len} bars of live feature history to build a sequence…</p>}
      </div>

      {/* Training metrics — checkpoint قد لا يحمل val داخليًا (NaN في المصدر ⇒
          null من الخادم ⇒ "—"، لا 0.0% مخترع). */}
      <div className="grid grid-cols-3 sm:grid-cols-5 gap-1.5">
        <MetricCard label="Val Acc" value={st.train_metrics.val_accuracy ?? null} format="pct" positive={st.train_metrics.val_accuracy != null ? st.train_metrics.val_accuracy > 0.5 : undefined} color="#ff3d81" />
        <MetricCard label="Val Loss" value={st.train_metrics.val_loss ?? null} format="ratio" color="#ff3d81" />
        <MetricCard label="Best Loss" value={st.train_metrics.best_val_loss ?? null} format="ratio" color="#ff3d81" />
        <MetricCard label="Seq Len" value={st.seq_len} color="#ff3d81" />
        <MetricCard label="Epochs" value={hp.epochs ?? 0} color="#ff3d81" />
      </div>
      {st.train_metrics.val_accuracy == null && (
        <div className="text-[9px] text-text-muted font-mono">
          Checkpoint has no internal validation metrics (— ≠ 0): this artifact was trained without a val split; evaluate externally via evaluate().
        </div>
      )}

      {/* Architecture hparams */}
      <div className="rounded-lg border border-border-primary/20 bg-bg-primary p-2.5">
        <div className="flex items-center gap-2 mb-1.5">
          <Layers className="h-3 w-3" style={{ color: '#ff3d81' }} />
          <span className="text-[10px] font-mono font-semibold text-text-secondary">Architecture (LSTM + Multi-head Attention)</span>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-x-4 gap-y-1 text-[10px] font-mono">
          <div className="flex justify-between"><span className="text-text-muted">Hidden</span><span style={{ color: '#ff3d81' }}>{hp.hidden_size}</span></div>
          <div className="flex justify-between"><span className="text-text-muted">Layers</span><span className="text-text-primary">{hp.num_layers}</span></div>
          <div className="flex justify-between"><span className="text-text-muted">Attention Heads</span><span className="text-text-primary">{hp.num_heads}</span></div>
          <div className="flex justify-between"><span className="text-text-muted">Dropout</span><span className="text-text-primary">{hp.dropout}</span></div>
          <div className="flex justify-between"><span className="text-text-muted">LR</span><span className="text-text-primary">{hp.lr}</span></div>
          <div className="flex justify-between"><span className="text-text-muted">Batch</span><span className="text-text-primary">{hp.batch_size}</span></div>
          <div className="flex justify-between"><span className="text-text-muted">Patience</span><span className="text-text-primary">{hp.patience}</span></div>
          <div className="flex justify-between"><span className="text-text-muted">Features In</span><span style={{ color: '#ff3d81' }}>{st.input_features}</span></div>
        </div>
      </div>
    </div>
  );
}

function SentimentPanel() {
  const [st, setSt] = useState<SentimentStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [fetchError, setFetchError] = useState('');

  const fetchSentiment = useCallback(async (initial = false) => {
    if (initial) setLoading(true);
    try {
      const res = await fetch(`${API}/api/ml/ensemble/sentiment`);
      if (res.ok) {
        setSt(await res.json());
        setFetchError('');
      } else {
        setFetchError(`ML service unavailable (HTTP ${res.status})`);
      }
    } catch {
      setFetchError('ML service unavailable — restart with START-NEXUS.bat');
    }
    if (initial) setLoading(false);
  }, []);

  const testEndpoint = useCallback(async () => {
    try {
      const res = await fetch(`${API}/api/ml/ensemble/sentiment`, { method: 'GET', headers: { 'Content-Type': 'application/json' } });
      const data = await res.json();
      if (res.ok) {
        alert(`✅ Endpoint OK\nSymbol: ${data.symbol}\nConfigured: ${data.configured}\nReason: ${data.reason?.substring(0, 50)}...\nLatest scores: ${JSON.stringify(data.latest_scores)}`);
      } else {
        alert(`❌ HTTP ${res.status}: ${data.detail || 'Unknown error'}`);
      }
    } catch (err) {
      alert(`❌ Connection failed: ${err instanceof Error ? err.message : 'Unknown error'}`);
    }
  }, [API]);

  useEffect(() => {
    fetchSentiment(true);
    const id = setInterval(() => fetchSentiment(false), 30000);
    return () => clearInterval(id);
  }, [fetchSentiment]);

  if (loading) return <div className="flex items-center justify-center py-12 text-text-muted text-xs"><RefreshCw className="h-4 w-4 animate-spin mr-2" />Loading…</div>;

  const scores = st?.latest_scores ?? null;
  const hasScores = !!scores && Object.keys(scores).length > 0;

  return (
    <div className="space-y-3">
      {fetchError ? (
        <div className="rounded-lg border border-neon-red/30 bg-neon-red/5 p-4 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 text-neon-red mt-0.5 shrink-0" />
          <div>
            <p className="text-sm font-bold text-neon-red">ML service busy — retrying…</p>
            <p className="text-xs text-text-muted mt-1" dir="auto">{fetchError}</p>
          </div>
        </div>
      ) : (
        <div className="rounded-lg border border-neon-gold/30 bg-neon-gold/5 p-4 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 text-neon-gold mt-0.5 shrink-0" />
          <div className="min-w-0 flex-1">
            <p className={`text-sm font-bold ${st?.configured ? 'text-neon-cyan' : 'text-neon-gold'}`}>
              {st?.configured ? 'Configured — inference-only (no training)' : 'Awaiting local FinBERT cache'}
            </p>
            <p className="text-xs text-text-muted mt-1" dir="auto">{st?.reason ?? 'FinBERT scorer — no fit() required.'}</p>
            <p className="text-[10px] text-text-muted mt-2 font-mono">symbol: {st?.symbol ?? 'XAUUSD'} · ensemble weight: sentiment = 0.10 (active when a point-in-time headline is scored)</p>
          </div>
        </div>
      )}

      <div className="rounded-lg border border-border-primary/20 bg-bg-primary p-3">
        <div className="flex items-center justify-between mb-2">
          <span className="text-[10px] font-mono text-text-muted uppercase">Latest sentiment scores</span>
          <div className="flex items-center gap-1">
            <button onClick={() => fetchSentiment(false)} className="text-text-muted hover:text-text-secondary p-0.5" title="Refresh">
              <RefreshCw className="h-3 w-3" />
            </button>
            <button onClick={() => testEndpoint()} className="text-text-muted hover:text-text-secondary p-0.5" title="Test endpoint">
              <Globe className="h-3 w-3" />
            </button>
          </div>
        </div>
        {hasScores ? (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-[11px] font-mono">
            {(['positive', 'negative', 'neutral', 'compound'] as const).map((k) => {
              const v = Number(scores?.[k] ?? 0);
              const color = k === 'positive' ? 'text-neon-cyan' : k === 'negative' ? 'text-neon-red' : k === 'compound' ? (v >= 0 ? 'text-neon-cyan' : 'text-neon-red') : 'text-text-primary';
              return (
                <div key={k} className="rounded border border-border-primary/20 bg-bg-card px-2 py-1.5">
                  <div className="text-[10px] text-text-muted uppercase">{k}</div>
                  <div className={`text-sm font-bold ${color}`}>{v.toFixed(4)}</div>
                </div>
              );
            })}
          </div>
        ) : (
          <p className="text-[11px] text-text-muted" dir="auto">
            {st?.configured
              ? 'No headline scored yet — scores will appear after the first point-in-time headline is processed.'
              : 'Sentiment scores unavailable until FinBERT is configured.'}
          </p>
        )}
      </div>

      <div className="rounded-lg border border-border-primary/20 bg-bg-primary p-3">
        <span className="text-[10px] font-mono text-text-muted uppercase block mb-2">Current wiring</span>
        <ul className="text-[11px] text-text-muted space-y-1 list-disc list-inside">
          <li>FinBERT <span className="font-mono" dir="ltr">ProsusAI/finbert</span> — local HF cache only, no API key, no fit()</li>
          <li>Headlines from news cache / MT5 economic calendar, point-in-time filtered</li>
          <li>Vote joins the weighted ensemble (0.10) when a headline is scored; neutral abstains</li>
          <li>Service unavailable = ML service down; restart with START-NEXUS.bat</li>
        </ul>
      </div>
    </div>
  );
}

export default function ModelsPage() {
  const [activeTab, setActiveTab] = useState<TabId>('ml');
  const [traders, setTraders] = useState<AllTraders | null>(null);
  const [loading, setLoading] = useState(true);
  const [trainingModel, setTrainingModel] = useState<string | null>(null);
  const [error, setError] = useState('');

  const fetchAll = useCallback(async () => {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 8000);
    try {
      const res = await fetch(`${API}/api/ml/traders/status`, { signal: ctrl.signal });
      if (res.ok) { setTraders(await res.json()); setError(''); }
      else setError('Service unavailable');
    } catch { setError('ML service busy — retrying…'); }
    finally { clearTimeout(timer); setLoading(false); }
  }, []);

  useEffect(() => {
    fetchAll();
    const id = setInterval(fetchAll, 12_000);
    return () => clearInterval(id);
  }, [fetchAll]);

  const handleTrain = async (modelType: string) => {
    setTrainingModel(modelType);
    setError('');
    try {
      const res = await fetch(`${API}/api/ml/traders/train`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model_types: [modelType],
          symbols: [APPROVED_SYMBOL],
          timeframes: [APPROVED_TIMEFRAME],
          dataset_id: APPROVED_DATASET_ID,
        }),
      });
      if (!res.ok) {
        // لا نُخفى الفشل: نعرض سبب البوابة/التحقق (422/409).
        let detail = `HTTP ${res.status}`;
        try {
          const body = await res.json();
          if (body?.detail) detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail);
        } catch {/* no body */}
        setError(`Training request rejected: ${detail}`);
      }
    } catch (err) {
      setError(`Training request failed: ${err instanceof Error ? err.message : String(err)}`);
    }
    setTimeout(() => { setTrainingModel(null); fetchAll(); }, 3000);
  };

  const currentTab = TABS.find(t => t.id === activeTab)!;

  return (
    <div className="p-2 sm:p-3 w-full max-w-[1800px] mx-auto space-y-3">
      {/* Tab bar */}
      <div className="flex items-center gap-1 border-b border-border-primary/20 pb-1">
        {TABS.map((tab) => {
          const Icon = tab.icon;
          const isActive = tab.id === activeTab;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={cn(
                'flex items-center gap-1.5 px-3 py-1.5 rounded-t text-[11px] font-mono font-medium transition-all border-b-2',
                isActive
                  ? 'border-current text-text-primary bg-bg-card'
                  : 'border-transparent text-text-muted hover:text-text-secondary hover:bg-bg-tertiary/30'
              )}
              style={isActive ? { color: tab.color, borderColor: tab.color } : undefined}
            >
              <Icon className="h-3.5 w-3.5" />
              {tab.label}
              <span className="hidden sm:inline text-[9px] text-text-muted ml-1">{tab.desc}</span>
            </button>
          );
        })}
        <div className="flex-1" />
        <button onClick={fetchAll} disabled={loading} className="text-text-muted hover:text-text-secondary p-1">
          <RefreshCw className={cn('h-3.5 w-3.5', loading && 'animate-spin')} />
        </button>
      </div>

      {/* F2: روابط الصفحات التفصيلية (داخل Models فقط، بدون تغيير URLs) */}
      <div className="flex flex-wrap items-center gap-2 px-1 text-[10px] font-mono">
        <span className="text-text-muted">Model Details:</span>
        <Link href="/dashboard/ml-models" className="px-2 py-1 rounded border border-neon-cyan/30 text-neon-cyan hover:bg-neon-cyan/10 transition-colors">ML Trader</Link>
        <Link href="/dashboard/deep-learning" className="px-2 py-1 rounded border border-neon-purple/30 text-neon-purple hover:bg-neon-purple/10 transition-colors">DL Trader</Link>
        <Link href="/dashboard/reinforcement-learning" className="px-2 py-1 rounded border border-neon-green/30 text-neon-green hover:bg-neon-green/10 transition-colors">RL Trader</Link>
      </div>

      {error && !['hmm', 'lstm', 'sentiment'].includes(activeTab) && (
        <div className="flex items-center gap-2 px-3 py-1.5 rounded bg-neon-red/10 border border-neon-red/20 text-[10px] text-neon-red">
          <AlertCircle className="h-3 w-3" /> {error}
        </div>
      )}

      {/* Tab content */}
      {activeTab === 'hmm' ? (
        <HMMPanel />
      ) : activeTab === 'lstm' ? (
        <LstmPanel />
      ) : activeTab === 'sentiment' ? (
        <SentimentPanel />
      ) : (
        <ModelPanel
          perf={traders?.[activeTab as 'ml' | 'dl' | 'rl']?.performance ?? null}
          accentColor={currentTab.color}
          modelKey={activeTab}
          training={trainingModel === activeTab}
          onTrain={() => handleTrain(activeTab)}
        />
      )}

      {loading && !traders && (
        <div className="flex items-center justify-center py-12 text-text-muted text-xs">
          <RefreshCw className="h-4 w-4 animate-spin mr-2" /> Loading model status...
        </div>
      )}
    </div>
  );
}
