'use client';

import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity, AlertTriangle, CheckCircle2, Cpu, Database, GitBranch,
  Play, RefreshCw, ShieldAlert, Thermometer, XCircle,
} from 'lucide-react';
import { cn } from '@/lib/utils';
import {
  COUNTS, DASHBOARD_AGENTS, EXTENDED_BATCH, ISOLATED_FIX, SENSORS,
  type SensorDef, type SensorStatus,
} from '@/lib/data-readiness';
import { diagnose, VERDICT_META } from '@/lib/readiness-engine';
import {
  STATUS_SIGN, layerGlyph, symbolFor,
  type GlyphShape, type SymbolSpec,
} from '@/lib/sensor-symbols';

const API = '';
const DATA_API = '';
const FEATURES_API = '';
const ML_API = '';

interface Snapshot {
  imp?: any;
  mode?: any;
  retrain?: any;
  models?: any;
  features?: any;
  health?: any;
  ticks?: any;
  ohlcvSource?: any;
  registry?: any;
  econStats?: any;
  econEvents?: any;
  runtime?: any;
  apiPulse?: boolean[];
  lastAt?: string;
}

const STATUS_META: Record<SensorStatus, { label: string; cell: string; text: string; stroke: string; icon: React.ComponentType<{ className?: string }> }> = {
  ok: { label: 'سليم', cell: 'border-neon-green/60 bg-neon-green/15', text: 'text-neon-green', stroke: 'var(--neon-green)', icon: CheckCircle2 },
  warn: { label: 'تحذير', cell: 'border-neon-gold/60 bg-neon-gold/15', text: 'text-neon-gold', stroke: 'var(--neon-gold)', icon: AlertTriangle },
  fail: { label: 'عطل', cell: 'border-neon-red/60 bg-neon-red/15', text: 'text-neon-red', stroke: 'var(--neon-red)', icon: XCircle },
  unknown: { label: 'غير معروف', cell: 'border-border-secondary bg-bg-tertiary', text: 'text-text-muted', stroke: 'var(--text-muted)', icon: Activity },
};

async function getJson(url: string): Promise<any> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 2600);
  try {
    const r = await fetch(url, { signal: ctl.signal, cache: 'no-store' });
    if (!r.ok) return { __http: r.status };
    return await r.json();
  } catch {
    return { __error: true };
  } finally {
    clearTimeout(timer);
  }
}

function barStats(s: Snapshot): { n: number; total: number } {
  const tfs = (s.imp?.db_timeframes || {}) as Record<string, { rows?: number }>;
  return {
    n: Object.keys(tfs).length,
    total: Object.values(tfs).reduce((a, b) => a + (Number(b?.rows) || 0), 0),
  };
}

function evaluate(sensor: SensorDef, s: Snapshot): { status: SensorStatus; value: string } {
  switch (sensor.probe) {
    case 'bars':
    case 'barsDeviation': {
      const { n, total } = barStats(s);
      if (!n) return { status: 'fail', value: 'سجل الاستيراد غير متاح' };
      if (!total) return { status: 'fail', value: 'عدّاد الشموع غير متاح' };
      return total === COUNTS.bars
        ? { status: 'ok', value: `${total.toLocaleString('en-US')} شمعة · ${n} فريم` }
        : { status: 'warn', value: `${total.toLocaleString('en-US')} ≠ ${COUNTS.bars.toLocaleString('en-US')}` };
    }
    case 'ticks':
      return { status: 'warn', value: `${COUNTS.ticks.toLocaleString('en-US')} تيك (لقطة)` };
    case 'features': {
      const arr = Array.isArray(s.features) ? s.features : s.features?.data;
      const n = Array.isArray(arr) ? arr.length : 0;
      if (n >= 40) return { status: 'ok', value: `${n} ميزة حية` };
      if (s.features?.__http === 404 || s.features?.__error || n === 0)
        return { status: 'warn', value: 'لا ميزات حية (سوق مغلق)' };
      return { status: 'unknown', value: 'غير مقاس' };
    }
    case 'retrain':
      if (s.retrain?.training_in_progress === false) return { status: 'ok', value: 'لا تدريب نشط' };
      return { status: s.retrain ? 'warn' : 'unknown', value: s.retrain ? 'حالة غير متوقعة' : 'غير متاح' };
    case 'mode': {
      const m = String(s.mode?.mode ?? s.mode?.trading_mode ?? '').toLowerCase();
      if (m === 'paper') return { status: 'ok', value: 'PAPER' };
      if (!m) return { status: 'unknown', value: 'غير متاح' };
      return { status: 'warn', value: m.toUpperCase() };
    }
    // ── عائلات دفعة batch_mt5_live_sensors_20261128 ──
    case 'mt5': {
      if (s.health?.__error || s.health?.__http) return { status: 'unknown', value: 'صحة البيانات غير متاحة' };
      if (s.health?.mt5 === true) {
        const disc = Number(s.health?.mt5_disconnects ?? 0);
        return { status: disc > 0 && s.health?.mt5_recovered !== true ? 'warn' : 'ok', value: `متصل · انقطاع ${disc}` };
      }
      return { status: 'warn', value: 'MT5 غير متاح في /health' };
    }
    case 'tickLive': {
      const arr = Array.isArray(s.ticks?.data) ? s.ticks.data : Array.isArray(s.ticks) ? s.ticks : [];
      if (!arr.length) return { status: 'warn', value: 'لا تكتات في اللقطة' };
      const last = arr[arr.length - 1]?.time ?? arr[arr.length - 1]?.timestamp ?? '—';
      return { status: 'ok', value: `${arr.length} تكت · آخر ${String(last).slice(0, 19)}` };
    }
    case 'candleSource': {
      const src = String(s.ohlcvSource?.source ?? s.ohlcvSource?.data?.source ?? '');
      if (!src) return { status: 'unknown', value: 'مصدر الشمعة غير متاح' };
      return /duckdb|mt5_live/i.test(src)
        ? { status: 'ok', value: `المصدر ${src}` }
        : { status: 'warn', value: `مصدر غير متوقع: ${src}` };
    }
    case 'registry': {
      const r = s.registry?.registry ?? s.registry?.data?.registry ?? s.registry;
      return r
        ? { status: 'ok', value: 'سجل الرصيد التدريجي متاح' }
        : { status: 'warn', value: 'سجل الاستيراد غير متاح' };
    }
    case 'econStats': {
      const e = s.econStats?.stats ?? s.econStats;
      const n = Number(e?.event_count ?? e?.events ?? e?.total ?? 0);
      return n > 0 ? { status: 'ok', value: `${n} أحداث اقتصادية` } : { status: 'warn', value: 'إحصاء التقويم غير متاح' };
    }
    case 'econEvents': {
      const arr = Array.isArray(s.econEvents?.events) ? s.econEvents.events : Array.isArray(s.econEvents) ? s.econEvents : [];
      return arr.length
        ? { status: 'ok', value: `${arr.length} حدث · point-in-time` }
        : { status: 'warn', value: 'لا أحداث في اللقطة' };
    }
    case 'runtime': {
      const st = s.runtime?.state;
      if (!st) return { status: 'unknown', value: 'state.json غير مقروء' };
      const services = st.services && typeof st.services === 'object' ? Object.values(st.services).filter(Boolean).length : 0;
      const good = st.status === 'running' && st.dashboard === true;
      return {
        status: good ? 'ok' : 'warn',
        value: `${String(st.status)} · ${services}/9 · dashboard=${st.dashboard ? 'true' : 'false'} · pid ${String(st.manager_pid ?? '—')}`,
      };
    }
    case 'dbStats': {
      const db = Array.isArray(s.runtime?.db) ? s.runtime.db : [];
      if (!db.length) return { status: 'unknown', value: 'ميتاداتا القواعد غير متاحة' };
      const present = db.filter((x: any) => x.exists).length;
      const nexus = db.find((x: any) => x.name === 'nexus.duckdb');
      return present >= 2
        ? { status: 'ok', value: `${present}/${db.length} ملفات · nexus ${Math.round(Number(nexus?.bytes ?? 0) / 1048576)}MB` }
        : { status: 'fail', value: `${present}/${db.length} ملفات فقط` };
    }
    case 'apiPulse': {
      const a = Array.isArray(s.apiPulse) ? s.apiPulse : [];
      const n = a.filter(Boolean).length;
      if (n === 4) return { status: 'ok', value: `${n}/4 نبضات 200` };
      if (n === 0) return { status: 'unknown', value: 'لا نبضات مقاسة' };
      return { status: 'warn', value: `${n}/4 نبضات 200` };
    }
    case 'static':
    default:
      return { status: sensor.staticStatus ?? 'unknown', value: sensor.staticValue ?? '—' };
  }
}

function Spark({ values, color }: { values: number[]; color: string }) {
  if (values.length < 2) return <div className="h-5 w-full" />;
  const pts = values
    .map((v, i) => `${(i / (values.length - 1)) * 100},${22 - v * 18}`)
    .join(' ');
  return (
    <svg viewBox="0 0 100 24" preserveAspectRatio="none" className="h-5 w-full" aria-hidden>
      <polyline points={pts} fill="none" stroke={color} strokeWidth="1.6" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

/** رسم معبّر لكل عائلة حساس — أدوات واقعية مبسّطة بلا مكوّن خارجي ولا تغيير للقياس. */
function GlyphArt({ shape }: { shape: GlyphShape }) {
  const line = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const };
  const faint = { ...line, strokeOpacity: 0.55, strokeWidth: 1.1 };
  switch (shape) {
    case 'counter':
      return <>
        <rect {...line} x="2.5" y="5" width="19" height="14" rx="1.5" />
        {[6, 12, 18].map((x) => <rect key={x} {...faint} x={x - 2.2} y="8" width="4.4" height="8" rx="0.6" />)}
        {[6, 12, 18].map((x) => <path key={`n${x}`} {...line} d={`M${x - 1.2} 13.8 L${x} 9.2 L${x + 1.2} 13.8 M${x - 0.9} 12.4 H${x + 0.9}`} />)}
      </>;
    case 'twinCandle':
      return <>
        <line {...line} x1="7" y1="3" x2="7" y2="21" />
        <rect {...line} x="4.6" y="8" width="4.8" height="9" rx="0.6" />
        <line {...faint} x1="16.5" y1="4" x2="16.5" y2="20" />
        <rect {...faint} x="14.1" y="9" width="4.8" height="7" rx="0.6" />
        <path {...faint} d="M10 11h4" />
      </>;
    case 'gauge':
      return <>
        <path {...line} d="M3.5 17a8.5 8.5 0 0 1 17 0" />
        <path {...line} d="M12 17 16.8 9.4" />
        <circle cx="12" cy="17" r="1.4" fill="currentColor" />
        {[4, 12, 20].map((x) => <path key={x} {...faint} d={`M${x} 16.2v1.8`} />)}
      </>;
    case 'tickWave':
      return <>
        <path {...line} d="M2 13h3l2-6 2 12 2-9 2 6 2-4 2 3h5" />
        {([[7, 7], [11, 19], [15, 10], [19, 12]] as [number, number][]).map(([x, y]) => <circle key={x} cx={x} cy={y} r="0.9" fill="currentColor" />)}
      </>;
    case 'ecg':
      return <polyline {...line} points="2,14 6,14 8.5,14 10,7 12,19 14,11 16,14 22,14" />;
    case 'apiBeat':
      return <>
        <polyline {...line} points="2,14 6,14 8,9 10,18 12,12 14,14 22,14" />
        {[8, 12, 16, 20].map((x) => <circle key={x} cx={x} cy="20.5" r="0.9" fill="currentColor" />)}
      </>;
    case 'punch':
      return <>
        <rect {...line} x="3" y="4" width="18" height="16" rx="1.2" />
        <path {...faint} d="M9 4v16M15 4v16" />
        {[7.5, 12.5, 17.5].flatMap((y) => [6, 12, 18].map((x, i) => {
          const on = (i + Math.round(y)) % 3 === 0;
          return <circle key={`${x}-${y}`} cx={x} cy={y} r={on ? 1.3 : 0.7} fill="currentColor" opacity={on ? 1 : 0.45} />;
        }))}
      </>;
    case 'clock':
      return <>
        <circle {...line} cx="12" cy="12" r="9" />
        <path {...line} d="M12 6.5V12l4 2.5" />
        <path {...faint} d="M12 3v2.2" />
        <circle cx="20" cy="6" r="1.6" fill="currentColor" opacity="0.7" />
        <path {...faint} d="M18.6 5.2a2 2 0 0 1 2.8 1.6" />
      </>;
    case 'sieve':
      return <>
        <path {...line} d="M3 5h18l-7 8v7l-4 1.5V13z" />
        {[8, 12, 16].map((x) => <circle key={x} cx={x} cy="7.2" r="0.8" fill="currentColor" />)}
        <path {...faint} d="M7 20v2M12 20.5v2M17 20v2" />
      </>;
    case 'server':
      return <>
        {[6, 12, 18].map((y) => <rect key={y} {...line} x="2.5" y={y - 2} width="19" height="4" rx="0.8" />)}
        {[6, 12, 18].flatMap((y) => [6, 9, 12, 15, 18, 20.5].map((x) => (
          <circle key={`${y}-${x}`} cx={x} cy={y} r="0.55" fill="currentColor" opacity={x === 20.5 ? 0.4 : 0.9} />
        )))}
      </>;
    case 'db':
      return <>
        {[7, 12, 17].map((cy) => <ellipse key={cy} {...line} cx="12" cy={cy} rx="8" ry="2.6" />)}
        <path {...line} d="M4 7v10c0 1.5 3.6 2.6 8 2.6s8-1.1 8-2.6V7" />
        <path {...faint} d="M4 12c0 1.5 3.6 2.6 8 2.6s8-1.1 8-2.6" />
      </>;
    case 'lock':
      return <>
        <rect {...line} x="4.5" y="10" width="15" height="10" rx="1.5" />
        <path {...line} d="M8 10V7a4 4 0 0 1 8 0v3" />
        <circle cx="12" cy="14.8" r="1.3" fill="currentColor" />
        <path {...line} d="M3 21 21 3" strokeOpacity="0.8" />
        <path {...faint} d="M3 5 21 21" />
      </>;
    case 'seal':
      return <>
        <circle {...line} cx="12" cy="11" r="7" />
        <path {...faint} d="M8 11.5 11 14l5-6" />
        <path {...line} d="M7 19.5 12 22l5-2.5" />
      </>;
    case 'sealBroken':
      return <>
        <path {...line} d="M5 7a7 7 0 0 1 14 0" />
        <path {...line} d="M19 7 15.5 10 18 14l-4 3-2-2.5" />
        <path {...faint} d="M3 20 9 22l3-2 3 2 6-2" />
      </>;
    case 'fingerprint':
      return <>
        {[4, 6.5, 9].map((r) => <path key={r} {...line} d={`M${12 - r} 20a${r} ${r} 0 0 1 ${2 * r} 0`} />)}
        <path {...faint} d="M9.5 20v-8a2.5 2.5 0 0 1 5 0v8" />
        <path {...faint} d="M18 5l2 -1.5M19.5 8l2 -1" />
      </>;
    case 'split':
      return <>
        <path {...line} d="M2 12h5M10 12h4M16 12h6" />
        <path {...faint} d="M7 6v12M14 6v12" strokeDasharray="2 2" />
        <circle cx="2" cy="12" r="0.9" fill="currentColor" /><circle cx="22" cy="12" r="0.9" fill="currentColor" />
      </>;
    case 'strongbox':
      return <>
        <rect {...line} x="3" y="6" width="18" height="14" rx="1.2" />
        <path {...line} d="M2.5 3.5h19V6h-19z" />
        <circle cx="12" cy="13" r="2.6" {...line} />
        <path {...faint} d="M6 13h3.2M14.8 13H18M12 15.6V19" />
        <path {...line} d="M9 9.5h6" strokeDasharray="2 1.5" />
      </>;
    case 'antenna':
      return <>
        <path {...line} d="M12 21V8" />
        <circle cx="12" cy="6" r="1.6" fill="currentColor" />
        <path {...line} d="M6.5 6Q12 2.5 17.5 6" />
        <path {...faint} d="M3.5 4.5Q12 1 20.5 4.5" />
        <path {...line} d="M8.5 21h7" />
      </>;
    case 'badge':
      return <>
        <circle {...line} cx="12" cy="3.5" r="1.4" />
        <rect {...line} x="3" y="6" width="18" height="15" rx="2" />
        <path {...line} d="M8 10v7M8 10h2.5a2.5 2.5 0 0 1 0 5H8" />
        <path {...faint} d="M15 10v7" strokeDasharray="2 1.5" />
      </>;
    case 'notebook':
      return <>
        <rect {...line} x="5" y="3" width="15" height="18" rx="1" />
        {[7, 12, 17].map((y) => <circle key={y} {...line} cx="4" cy={y} r="1.2" />)}
        <path {...line} d="M8.5 8h8" />
        <path {...faint} d="M8.5 13h8M8.5 17h5" strokeDasharray="2 1.5" />
      </>;
    case 'calendar':
      return <>
        <rect {...line} x="3" y="5" width="18" height="16" rx="1.5" />
        <path {...line} d="M3 10h18M8 3v4M16 3v4" />
        {[8, 12, 16].flatMap((y) => [7, 12, 17].map((x) => <circle key={`${x}-${y}`} cx={x} cy={y} r="0.85" fill="currentColor" opacity="0.55" />))}
      </>;
    case 'pinCalendar':
      return <>
        <rect {...line} x="3" y="5" width="18" height="16" rx="1.5" />
        <path {...line} d="M3 10h18M8 3v4M16 3v4" />
        <circle cx="12" cy="15" r="1.6" {...line} />
        <path {...line} d="M12 10.5v2M12 17.5v2" />
      </>;
    case 'layers':
      return <>
        {[8, 12, 16].map((y) => <path key={y} {...line} d={`M12 ${y - 5} 21 ${y - 0.5} 12 ${y + 4} 3 ${y - 0.5}z`} />)}
      </>;
    case 'candle':
      return <>
        <line {...line} x1="8" y1="3" x2="8" y2="21" />
        <rect {...line} x="5.4" y="8" width="5.2" height="9" rx="0.6" />
        <path {...faint} d="M8 21v2" />
      </>;
    case 'wave':
      return <polyline {...line} points="2,14 6,14 9,7 12,18 15,9 18,14 22,14" />;
    case 'cube':
    default:
      return <>
        <path {...line} d="M12 2.5 21 7.5v9L12 21.5 3 16.5v-9z" />
        <path {...line} d="M3 7.5 12 12.5 21 7.5M12 12.5v9" />
      </>;
  }
}

function SensorGlyph({ spec, className, monochrome, label }: { spec: SymbolSpec; className?: string; monochrome?: boolean; label?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      className={className}
      style={monochrome ? undefined : { color: spec.tint }}
      role={label ? 'img' : undefined}
      aria-label={label}
      aria-hidden={label ? undefined : true}
      focusable="false"
    >
      {label ? <title>{label}</title> : null}
      <GlyphArt shape={spec.shape} />
    </svg>
  );
}

/** خط نبض مصغّر للعائلة: متوسط رتب الأعضاء عبر آخر 24 دورة GET، بلا مصدر جديد. */
function MiniSpark({ values, color }: { values: number[]; color: string }) {
  if (values.length < 2) return <div className="h-2 w-full" aria-hidden />;
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 24},${7 - Math.max(0, Math.min(1, v)) * 6}`).join(' ');
  return (
    <svg viewBox="0 0 24 8" preserveAspectRatio="none" className="mt-1 h-2 w-full" aria-hidden focusable="false">
      <polyline points={pts} fill="none" stroke={color} strokeWidth="1.4" vectorEffect="non-scaling-stroke" />
    </svg>
  );
}

// 12 بروباً حياً فقط تُمنح نقطة ممتلئة؛ الباقي وثائقي (L32).
const LIVE_PROBES = new Set([
  'bars', 'barsDeviation', 'mode',
  'mt5', 'tickLive', 'candleSource', 'registry', 'econStats', 'econEvents',
  'runtime', 'dbStats', 'apiPulse',
]);

const COLS = 4;
const ROWS = Math.ceil(SENSORS.length / COLS);
function pos(i: number) {
  const row = Math.floor(i / COLS);
  const raw = i % COLS;
  const col = row % 2 === 0 ? raw : COLS - 1 - raw;
  // توزيع الصفوف على كامل viewBox حتى لا يقع الصفان الأخيران خارجه (راجع J21).
  return { x: 12.5 + col * (100 / COLS), y: (row + 0.5) * (100 / ROWS) };
}

export default function DataReadinessPage() {
  const [snap, setSnap] = useState<Snapshot>({});
  const [selected, setSelected] = useState<string>('H02-GAT-001');
  const [history, setHistory] = useState<Record<string, number[]>>({});
  const [busy, setBusy] = useState(false);
  // إيقاف/تشغيل الحساس محلياً في الواجهة فقط — لا يوقف أي خدمة ولا يُرسل طلباً.
  const [paused, setPaused] = useState<Set<string>>(new Set());
  const [showCleanup, setShowCleanup] = useState(false);

  const load = useCallback(async () => {
    setBusy(true);
    const [imp, mode, retrain, models, features, health, ticks, ohlcvSource, registry, econStats, econEvents, runtime, apiPulse] = await Promise.all([
      getJson(`${DATA_API}/api/data/import/progress/XAUUSD`),
      getJson(`${API}/api/system/mode`),
      getJson(`${ML_API}/api/ml/retrain/status`),
      getJson(`${ML_API}/api/ml/models/status`),
      getJson(`${FEATURES_API}/api/features/XAUUSD/M5`),
      getJson('/svc-health/data'),
      getJson(`${DATA_API}/api/data/ticks/XAUUSD?count=50`),
      getJson(`${DATA_API}/api/data/ohlcv-source/XAUUSD/M5`),
      getJson(`${DATA_API}/api/data/import/registry/XAUUSD`),
      getJson(`${DATA_API}/api/data/economic/stats`),
      getJson(`${DATA_API}/api/data/economic/events?hours_back=24&hours_ahead=24&limit=50`),
      getJson('/runtime-snapshot'),
      Promise.all(['/svc-health/api','/svc-health/data','/svc-health/features','/svc-health/ml'].map((u) => getJson(u).then((r) => !r.__error && !r.__http))),
    ]);
    const next: Snapshot = { imp, mode, retrain, models, features, health, ticks, ohlcvSource, registry, econStats, econEvents, runtime, apiPulse, lastAt: new Date().toLocaleTimeString('ar') };
    setSnap(next);
    setHistory((prev) => {
      const out: Record<string, number[]> = { ...prev };
      for (const s of SENSORS) {
        // الحساس الموقوف محلياً قناع عرض فقط: لا يُكرَّر له إدخال نبض (M31).
        if (paused.has(s.id)) continue;
        const v = evaluate(s, next).status;
        // توحيد رتبة «مجهول» مع readiness-engine STATUS_VALUE (J22/M29).
        const rank = v === 'ok' ? 1 : v === 'warn' ? 0.5 : v === 'fail' ? 0 : 0.25;
        out[s.id] = [...(out[s.id] || []), rank].slice(-24);
      }
      return out;
    });
    setBusy(false);
  }, [paused]);

  useEffect(() => {
    load();
    const t = setInterval(load, 6000);
    return () => clearInterval(t);
  }, [load]);

  const states = useMemo(
    () => SENSORS.map((s) => paused.has(s.id)
      ? { sensor: s, status: 'unknown' as SensorStatus, value: 'موقوف محلياً — لا استطلاع' }
      : { sensor: s, ...evaluate(s, snap) }),
    [snap, paused],
  );
  const diag = useMemo(() => diagnose(states), [states]);
  const verdictMeta = VERDICT_META[diag.verdict];
  const qualityIssues = states.filter((x) => x.sensor.layer === 'جودة' && x.status !== 'ok');
  const active = states.find((x) => x.sensor.id === selected) ?? states[0];
  const ActiveMeta = STATUS_META[active.status];
  const activeSpec = symbolFor(active.sensor);
  const okCount = states.filter((x) => x.status === 'ok').length;
  const failCount = states.filter((x) => x.status === 'fail').length;
  const layers = useMemo(() => Array.from(new Set(SENSORS.map((s) => s.layer))), []);
  // مدرج العائلة: متوسط رتب الأعضاء عبر آخر 24 دورة GET محلية، بلا مصدر أو GET إضافي.
  const familyStats = useMemo(() => {
    const out: Record<string, { series: number[]; pulses: number; speed: number | null; paused: number; status: SensorStatus }> = {};
    for (const l of layers) {
      const members = states.filter((x) => x.sensor.layer === l);
      const active = members.filter((x) => !paused.has(x.sensor.id));
      const n = Math.min(24, ...active.map((x) => (history[x.sensor.id] || []).length));
      const series: number[] = [];
      for (let k = n; k >= 1; k--) {
        const vals = active
          .map((x) => (history[x.sensor.id] || [])[(history[x.sensor.id] || []).length - k])
          .filter((v): v is number => typeof v === 'number');
        if (vals.length) series.push(vals.reduce((a, b) => a + b, 0) / vals.length);
      }
      const pulses = active.reduce((a, x) => a + (history[x.sensor.id] || []).length, 0);
      const speed = series.length >= 2
        ? Math.round((series[series.length - 1] - series[series.length - 2]) * 100)
        : null;
      const status: SensorStatus = members.some((x) => x.status === 'fail') ? 'fail'
        : members.some((x) => x.status === 'warn') ? 'warn'
        : members.every((x) => x.status === 'ok') ? 'ok' : 'unknown';
      out[l] = { series, pulses, speed, paused: members.length - active.length, status };
    }
    return out;
  }, [layers, states, history, paused]);

  return (
    <div className="flex h-full flex-col gap-3 overflow-y-auto p-4" dir="rtl">
      <style>{`@keyframes nexusFlow{to{stroke-dashoffset:-20}} .nexus-spring{animation:nexusFlow 1.1s linear infinite;}`}</style>

      <header className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2">
          <Thermometer className="h-5 w-5 text-neon-cyan" />
          <h1 className="text-lg font-bold text-text-primary">خريطة جاهزية البيانات — حساسات حيّة</h1>
        </div>
        <span className="rounded border border-neon-cyan/40 bg-neon-cyan/10 px-2 py-0.5 font-mono text-[10px] text-neon-cyan">
          {ISOLATED_FIX.batch}
        </span>
        <span className="rounded border border-neon-purple/40 bg-neon-purple/10 px-2 py-0.5 font-mono text-[10px] text-neon-purple">
          {EXTENDED_BATCH.batch} · {EXTENDED_BATCH.cycles}
        </span>
        <div className="mr-auto flex items-center gap-2 font-mono text-[10px] text-text-muted">
          <span className="text-neon-green">{okCount} سليم</span>
          <span>·</span>
          <span className="text-neon-gold">{SENSORS.length - okCount - failCount} تحذير</span>
          <span>·</span>
          <span className="text-neon-red">{failCount} عطل</span>
          <span>· تحديث {snap.lastAt || '—'}</span>
          <button
            type="button"
            onClick={load}
            disabled={busy}
            className="rounded border border-border-accent px-2 py-1 text-neon-purple disabled:opacity-50"
          >
            <RefreshCw className={cn('h-3 w-3 inline', busy && 'animate-spin')} /> تحديث
          </button>
        </div>
      </header>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-6">
        {[
          ['شموع', COUNTS.bars.toLocaleString('en-US')],
          ['صفوف تدريب', COUNTS.trainingRows.toLocaleString('en-US')],
          ['تيكات (لقطة)', COUNTS.ticks.toLocaleString('en-US')],
          ['سجلات Redis', COUNTS.redisRecords.toLocaleString('en-US')],
          ['أرشيف', `${COUNTS.ledgerEntries} إدخال`],
          ['الوضع', 'PAPER'],
        ].map(([k, v]) => (
          <div key={k} className="rounded-lg border border-border-secondary bg-bg-card px-3 py-2">
            <div className="text-[9px] text-text-muted">{k}</div>
            <div className="font-mono text-xs font-bold text-text-primary" dir="auto">{v}</div>
          </div>
        ))}
      </div>

      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-border-secondary bg-bg-card px-3 py-2 font-mono text-[10px]">
        <span className="text-text-muted">قياس حي (GET فقط):</span>
        <span>mode: <b className={String(snap.mode?.mode ?? snap.mode?.trading_mode ?? '').toLowerCase() === 'paper' ? 'text-neon-green' : 'text-neon-gold'}>{String(snap.mode?.mode ?? snap.mode?.trading_mode ?? '—').toUpperCase()}</b></span>
        <span>retrain: <b className={snap.retrain?.training_in_progress === false ? 'text-neon-green' : 'text-neon-gold'}>{snap.retrain?.training_in_progress === false ? 'idle' : snap.retrain ? 'state?' : '—'}</b></span>
        <span>features: <b className="text-neon-cyan">{Array.isArray(snap.features) ? snap.features.length : Array.isArray(snap.features?.data) ? snap.features.data.length : snap.features?.__http === 404 ? '404' : '—'}</b></span>
        <span>models: <b className="text-neon-cyan">{snap.models?.__http === 404 ? '404' : snap.models ? 'available' : '—'}</b></span>
        <span>ops: <b className={snap.runtime?.state?.status === 'running' ? 'text-neon-green' : 'text-neon-gold'}>{String(snap.runtime?.state?.status ?? '—')}</b></span>
        <span>pulse: <b className="text-neon-cyan">{snap.apiPulse?.filter(Boolean).length ?? 0}/4</b></span>
        <span>pid: <b className="font-mono text-text-secondary" dir="auto">{String(snap.runtime?.state?.manager_pid ?? '—')}</b></span>
        <span className="mr-auto text-neon-purple">{COUNTS.sensors} حساساً · +{COUNTS.extendedSensors} موسّع · {COUNTS.cycles} دورة · صفر POST</span>
      </div>

      <section className={cn('rounded-xl border p-3', verdictMeta.cls)}>
        <div className="mb-3 flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 text-xs font-bold text-text-secondary">
            <ShieldAlert className={cn('h-4 w-4', verdictMeta.text)} /> التشخيص الذكي القابل للتفسير
          </div>
          <span className={cn('rounded border px-2 py-0.5 font-mono text-[10px] font-bold', verdictMeta.cls, verdictMeta.text)}>
            {verdictMeta.label}
          </span>
          <span className="mr-auto font-mono text-[10px] text-text-muted">
            جاهزية مرجّحة {diag.progress}% · ثقة تقديرية {diag.confidence}% · {diag.blocking.length} عطل حاجز
          </span>
        </div>
        <div className="mb-3 text-sm font-bold text-text-primary" dir="rtl">{diag.headline}</div>
        <div className="mb-3 h-1.5 w-full overflow-hidden rounded bg-bg-tertiary">
          <div className={cn('h-full rounded transition-all', diag.progress >= 75 ? 'bg-neon-green' : diag.progress >= 55 ? 'bg-neon-gold' : 'bg-neon-red')} style={{ width: `${diag.progress}%` }} />
        </div>
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-3">
          <div className="rounded-lg border border-border-secondary bg-bg-card p-2">
            <div className="mb-1 font-mono text-[10px] text-neon-purple">سلسلة السبب الجذري</div>
            {diag.chain.length ? diag.chain.map((s, i) => (
              <div key={s.id} className="truncate text-[10px] text-text-secondary" dir="auto">
                {i + 1}. {s.id} · {s.name}
              </div>
            )) : <div className="text-[10px] text-neon-green">لا أعطال مُكتشفة حالياً</div>}
          </div>
          <div className="rounded-lg border border-border-secondary bg-bg-card p-2">
            <div className="mb-1 font-mono text-[10px] text-neon-cyan">أضعف الطبقات</div>
            {diag.stageScores.slice(0, 4).map((s) => (
              <div key={s.layer} className="flex items-center justify-between gap-2 text-[10px] text-text-secondary">
                <span>{s.layer} ({s.total})</span>
                <span className="font-mono" dir="auto">{s.score}%</span>
              </div>
            ))}
          </div>
          <div className="rounded-lg border border-border-secondary bg-bg-card p-2">
            <div className="mb-1 font-mono text-[10px] text-neon-gold">إجراءات موصى بها (تشخيصية فقط)</div>
            {diag.actions.slice(0, 3).map((a, i) => (
              <div key={i} className="mb-0.5 text-[10px] leading-tight text-text-secondary" dir="auto">{a}</div>
            ))}
          </div>
        </div>
        <div className="mt-2 border-t border-border-secondary pt-2 text-[9px] leading-relaxed text-text-muted">
          {diag.rules.map((r, i) => <div key={i} dir="auto">{r}</div>)}
        </div>
      </section>

      <section className="rounded-xl border border-border-secondary bg-bg-card p-3">
        <div className="mb-2 flex flex-wrap items-center gap-2 text-xs font-bold text-text-secondary">
          <Activity className="h-4 w-4 text-neon-cyan" /> مدرج النبض والسرعة لكل عائلة (محلي من الاستطلاع)
          <span className="mr-auto text-[9px] font-normal text-text-muted">كل نبضة = دورة GET · السرعة = فرق رتب آخر دورتين · نافذة 24 دورة · لا LLM</span>
        </div>
        <div className="flex flex-wrap gap-2">
          {layers.map((l) => {
            const spec = layerGlyph(l);
            const f = familyStats[l];
            const members = states.filter((x) => x.sensor.layer === l);
            const ok = members.filter((x) => x.status === 'ok').length;
            const warn = members.filter((x) => x.status === 'warn').length;
            const fail = members.filter((x) => x.status === 'fail').length;
            const label = `${l}: ${spec.meaning} · ${f.series.length}/24 دورة · ${f.pulses} نبضة عضو · السرعة ${f.speed === null ? 'غير مقاسة' : `${f.speed > 0 ? '+' : ''}${f.speed}% لكل دورة`} · سليم ${ok} · تحذير ${warn} · عطل ${fail}${f.paused ? ` · ${f.paused} موقوف محلياً` : ''}`;
            return (
              <div key={l} className="w-[150px] rounded border border-border-secondary bg-bg-tertiary p-1.5" title={label} aria-label={label}>
                <div className="flex items-center gap-1">
                  <SensorGlyph spec={spec} label={`${l}: ${spec.meaning}`} className="h-5 w-5 shrink-0" />
                  <span className="truncate text-[9px] text-text-muted" dir="auto">{l}</span>
                  {f.paused > 0 && <span className="mr-auto font-mono text-[8px] text-text-muted">{f.paused} موقوف</span>}
                </div>
                <div className="mt-1 flex items-baseline gap-2" dir="rtl">
                  <bdi dir="ltr" className="font-mono text-[11px] font-bold text-neon-cyan">{f.series.length}/24</bdi>
                  <span className="text-[8px] text-text-muted">دورة</span>
                  <bdi dir="ltr" className={cn('mr-auto font-mono text-[10px]', f.speed === null ? 'text-text-muted' : f.speed > 0 ? 'text-neon-green' : f.speed < 0 ? 'text-neon-red' : 'text-text-muted')}>
                    {f.speed === null ? '—' : `${f.speed > 0 ? '+' : ''}${f.speed}%`}
                  </bdi>
                  <span className="text-[8px] text-text-muted">/دورة</span>
                </div>
                <MiniSpark values={f.series} color={STATUS_META[f.status].stroke} />
                <div className="mt-0.5 truncate font-mono text-[8px] text-text-muted" dir="rtl">⚡{f.pulses} نبضة عضو · سليم {ok} · تحذير {warn} · عطل {fail}</div>
              </div>
            );
          })}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-border-secondary pt-2">
          {qualityIssues.length > 0 && (
            <button
              type="button"
              onClick={() => setShowCleanup((v) => !v)}
              className="rounded border border-neon-gold/50 bg-neon-gold/10 px-2 py-1 text-[10px] text-neon-gold"
            >
              <ShieldAlert className="mr-1 inline h-3 w-3" /> معاينة تنظيف الشوائب ({qualityIssues.length})
            </button>
          )}
          <span className="text-[9px] text-text-muted">المعاينة محلية بلا POST ولا DDL ولا كتابة قاعدة.</span>
        </div>
        {showCleanup && (
          <div className="mt-2 rounded border border-neon-gold/40 bg-neon-gold/5 p-2 text-[10px] text-text-secondary">
            <div className="mb-1 font-bold text-neon-gold">خطة مقترحة (لا تُنفَّذ)</div>
            {qualityIssues.map((x) => (
              <div key={x.sensor.id} dir="auto" className="mb-0.5">
                {x.sensor.id}: {x.sensor.fault} — المصدر: {x.sensor.source} — الشفرة: {x.sensor.codeRef}
              </div>
            ))}
            <div className="mt-1 text-neon-red">تنفيذ أي تنظيف يتطلب دفعة مسمّاة ونسخة معزولة وإذن مالك منفصل؛ لا كتابة على data/nexus.duckdb ولا data/training.duckdb.</div>
          </div>
        )}
      </section>

      <div className="grid min-h-[420px] grid-cols-1 gap-3 xl:grid-cols-[1fr_360px]">
        <section className="relative rounded-xl border border-border-secondary bg-bg-card p-3">
          <div className="mb-2 flex items-center gap-2 text-xs font-bold text-text-secondary">
            <Activity className="h-4 w-4 text-neon-purple" /> الخريطة الحرارية المتسلسلة — انقر أي حساس لعرض خصائصه
          </div>
          <div className="relative grid grid-cols-4 gap-3 p-2">
            <svg className="pointer-events-none absolute inset-0 h-full w-full" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden>
              {states.slice(1).map((x, i) => {
                const a = pos(i);
                const b = pos(i + 1);
                const cy = Math.min(97, Math.max(3, (a.y + b.y) / 2 + (i % 2 ? 7 : -7)));
                const d = `M ${a.x} ${a.y} Q ${(a.x + b.x) / 2} ${cy} ${b.x} ${b.y}`;
                return (
                  <path
                    key={x.sensor.id}
                    d={d}
                    fill="none"
                    stroke={STATUS_META[x.status].stroke}
                    strokeOpacity="0.75"
                    strokeWidth="0.7"
                    strokeDasharray="2 3"
                    vectorEffect="non-scaling-stroke"
                    className="nexus-spring"
                  />
                );
              })}
            </svg>
            {states.map((x, i) => {
              const M = STATUS_META[x.status];
              const Icon = M.icon;
              const hist = history[x.sensor.id] || [];
              const speed = hist.length > 1 ? Math.round((hist[hist.length - 1] - hist[hist.length - 2]) * 100) : 0;
              return (
                <button
                  key={x.sensor.id}
                  type="button"
                  onClick={() => setSelected(x.sensor.id)}
                  aria-label={`${x.sensor.name}: ${M.label}`}
                  className={cn(
                    'relative z-10 flex min-h-[86px] flex-col gap-1 rounded-lg border p-2 text-right transition',
                    M.cell,
                    selected === x.sensor.id && 'ring-1 ring-neon-purple',
                  )}
                >
                  <SensorGlyph spec={symbolFor(x.sensor)} monochrome className="pointer-events-none absolute -bottom-2 -left-1 h-12 w-12 text-neon-purple opacity-[0.38]" />
                  <div className="relative flex items-center justify-between gap-1">
                    <span className="flex items-center gap-1">
                      <SensorGlyph spec={symbolFor(x.sensor)} monochrome className="h-5 w-5 shrink-0" />
                      <span className={cn('font-mono text-[9px]', M.text)}>#{x.sensor.stage}</span>
                      <span className="font-mono text-[8px] text-text-muted" title={LIVE_PROBES.has(x.sensor.probe) ? 'مقاس حياً عبر GET' : 'وصف من الوثائق/الشفرة'}>
                        {LIVE_PROBES.has(x.sensor.probe) ? '●' : '○'}
                      </span>
                    </span>
                    <span className="flex items-center gap-1">
                      <span className={cn('flex h-4 w-4 items-center justify-center rounded border font-mono text-[10px]', M.cell, M.text)} title={M.label}>{STATUS_SIGN[x.status]}</span>
                      <Icon className={cn('h-3 w-3', M.text)} />
                    </span>
                  </div>
                  <div className="text-[10px] font-bold leading-tight text-text-primary">{x.sensor.name}</div>
                  <div className={cn('font-mono text-[9px] leading-tight', M.text)} dir="auto">{x.value}</div>
                  <div className="flex items-center justify-between font-mono text-[8px] text-text-muted" dir="auto">
                    <span>⚡{hist.length} نبضة</span>
                    <span className={speed > 0 ? 'text-neon-green' : speed < 0 ? 'text-neon-red' : ''}>{speed > 0 ? `+${speed}%` : `${speed}%`}/دورة</span>
                  </div>
                  <Spark values={hist} color={M.stroke} />
                </button>
              );
            })}
          </div>
          <div className="mt-3 flex flex-wrap gap-2 border-t border-border-secondary pt-2">
            {layers.map((l) => (
              <span key={l} className="rounded bg-bg-tertiary px-2 py-0.5 font-mono text-[9px] text-text-secondary">{l}</span>
            ))}
          </div>
        </section>

        <aside className="flex flex-col gap-3">
          <section className="rounded-xl border border-border-secondary bg-bg-card p-3">
            <div className="mb-2 flex items-center gap-2 text-xs font-bold text-text-secondary">
              <Cpu className="h-4 w-4 text-neon-cyan" /> خصائص الحساس — تشخيص العطل
            </div>
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="flex min-w-0 items-center gap-2">
                <SensorGlyph spec={activeSpec} monochrome label={`${active.sensor.name}: ${activeSpec.meaning}`} className="h-9 w-9 shrink-0 text-text-secondary" />
                <span className="min-w-0">
                  <span className="block text-sm font-bold text-text-primary">{active.sensor.name}</span>
                  <span className="block truncate font-mono text-[9px] text-text-muted" dir="rtl">{activeSpec.glyph} {activeSpec.meaning}</span>
                </span>
              </span>
              <span className={cn('shrink-0 rounded border px-2 py-0.5 font-mono text-[10px]', STATUS_META[active.status].cell, STATUS_META[active.status].text)}>
                {STATUS_SIGN[active.status]} {STATUS_META[active.status].label}
              </span>
            </div>
            <dl className="space-y-1.5 text-[10px]">
              {[
                ['الطبقة', active.sensor.layer],
                ['المرحلة', String(active.sensor.stage)],
                ['المصدر', active.sensor.source],
                ['الشفرة', active.sensor.codeRef],
                ['المتوقع', active.sensor.expected],
                ['المقاس', active.value],
              ].map(([k, v]) => (
                <div key={k} className="grid grid-cols-[minmax(66px,auto)_minmax(0,1fr)] gap-2 border-b border-border-secondary/60 pb-1">
                  <dt className="text-text-muted">{k}</dt>
                  <dd className="break-words font-mono leading-tight text-text-secondary" dir="auto">{v}</dd>
                </div>
              ))}
            </dl>
            {active.status !== 'ok' && (
              <div className="mt-2 flex gap-2 rounded border border-neon-gold/40 bg-neon-gold/10 p-2 text-[10px] text-neon-gold">
                <ShieldAlert className="h-4 w-4 shrink-0" />
                <span>{active.sensor.fault}</span>
              </div>
            )}
            <div className="mt-2">
              <Spark values={history[active.sensor.id] || []} color={STATUS_META[active.status].stroke} />
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5 border-t border-border-secondary pt-2">
              <button
                type="button"
                onClick={() => setPaused((prev) => {
                  const next = new Set(prev);
                  if (next.has(active.sensor.id)) next.delete(active.sensor.id);
                  else next.add(active.sensor.id);
                  return next;
                })}
                className="rounded border border-neon-purple/40 bg-neon-purple/10 px-2 py-1 text-[9px] text-neon-purple"
              >
                {paused.has(active.sensor.id) ? 'تشغيل الحساس محلياً' : 'إيقاف الحساس محلياً'}
              </button>
              <button
                type="button"
                disabled
                aria-disabled
                title="مقترح فقط: إيقاف الخدمة يحتاج إذن تشغيل منفصل، لا يُرسل أي طلب"
                className="cursor-not-allowed rounded border border-border-secondary bg-bg-tertiary px-2 py-1 text-[9px] text-text-muted"
              >
                إيقاف الخدمة (مقترح)
              </button>
              <button
                type="button"
                disabled
                aria-disabled
                title="مقترح فقط: إعادة تشغيل الخدمة تحتاج إذن تشغيل منفصل، لا يُرسل أي طلب"
                className="cursor-not-allowed rounded border border-border-secondary bg-bg-tertiary px-2 py-1 text-[9px] text-text-muted"
              >
                إعادة تشغيل الخدمة (مقترح)
              </button>
            </div>
            <div className="mt-1 text-[9px] leading-tight text-text-muted">
              زر الحساس يوقف استطلاعه في هذه الصفحة فقط. أزرار الخدمة معطّلة: لا إيقاف ولا إعادة تشغيل فعلي دون إذن منفصل.
            </div>
          </section>

          <section className="rounded-xl border border-neon-red/40 bg-neon-red/5 p-3">
            <div className="mb-2 flex items-center gap-2 text-xs font-bold text-neon-red">
              <GitBranch className="h-4 w-4" /> بوابة بدء التدريب
            </div>
            <div className="space-y-1 text-[10px] text-text-secondary">
              <div>النسخة المعزولة: <span className="text-neon-green">جاهزة ({ISOLATED_FIX.rows.toLocaleString('en-US')} صف / {ISOLATED_FIX.features} ميزة)</span></div>
              <div>الإنتاج: <span className="text-neon-green">قاعدة عقد-43 جاهزة</span> — `training_contract43.duckdb` + `dataset_registry` + اعتماد عبر تفويض مالك</div>
              <div>وسم الاعتماد تفويض مالك، <b>ليس توقيعاً بشرياً</b> ولا acceptance</div>
              <div>H10: <span className="text-neon-gold">مفتوح</span> · لا نموذج ولا حافة معتمدة</div>
            </div>
            <button
              type="button"
              disabled
              aria-disabled
              title="محجوب: أزرار التدريب تعمل من شاشة النماذج /dashboard/models — هذا الزر يبقى محجوباً بقرار منفصل"
              className="mt-3 flex w-full cursor-not-allowed items-center justify-center gap-2 rounded border border-border-secondary bg-bg-tertiary py-2 text-[11px] font-bold text-text-muted"
            >
              <Play className="h-3.5 w-3.5" /> بدء التدريب — محجوب هنا
            </button>
            <div className="mt-1 text-center text-[9px] text-text-muted">زر التدريب المعتمد: شاشة النماذج /dashboard/models (dataset_id صريح)</div>
          </section>
        </aside>
      </div>

      <section className="rounded-xl border border-border-secondary bg-bg-card p-3">
        <div className="mb-2 flex flex-wrap items-center gap-2 text-xs font-bold text-text-secondary">
          <GitBranch className="h-4 w-4 text-neon-cyan" /> معجم الرموز — المعنى بصرياً قبل قراءة الحالة
          <span className="mr-auto text-[9px] font-normal text-text-muted">الشكل = المعنى · اللون = الحالة · ● مقاس حي / ○ وثائقي · استدلال محلي قابل للتفسير · لا بيانات جديدة</span>
        </div>
        <div className="grid grid-cols-2 gap-1.5 sm:grid-cols-3 lg:grid-cols-6">
          {layers.map((l) => {
            const spec = layerGlyph(l);
            const count = states.filter((x) => x.sensor.layer === l).length;
            return (
              <div key={l} className="flex items-center gap-2 rounded border border-border-secondary bg-bg-tertiary p-1.5" title={spec.meaning} aria-label={`${l}: ${spec.meaning} (${count})`}>
                <SensorGlyph spec={spec} label={`${l}: ${spec.meaning}`} className="h-7 w-7 shrink-0" />
                <div className="min-w-0">
                  <div className="truncate text-[10px] font-bold text-text-primary" dir="auto">{l} <span className="font-mono text-[8px] text-text-muted">({count})</span></div>
                  <div className="truncate font-mono text-[9px]" style={{ color: spec.tint }} dir="rtl">{spec.glyph} {spec.meaning}</div>
                </div>
              </div>
            );
          })}
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-3 border-t border-border-secondary pt-2 font-mono text-[9px] text-text-muted">
          <span>دلالة الحالة:</span>
          {(['ok', 'warn', 'fail', 'unknown'] as SensorStatus[]).map((st) => (
            <span key={st} className={cn('flex items-center gap-1', STATUS_META[st].text)}>
              <span className={cn('flex h-4 w-4 items-center justify-center rounded border', STATUS_META[st].cell)}>{STATUS_SIGN[st]}</span>
              {STATUS_META[st].label}
            </span>
          ))}
          <span className="mr-auto">الرمز لا يُنتج قيمة، بل يشرح طبيعة الحساس؛ القياس من GET فقط.</span>
        </div>
      </section>

      <section className="rounded-xl border border-border-secondary bg-bg-card p-3">
        <div className="mb-2 flex items-center gap-2 text-xs font-bold text-text-secondary">
          <Database className="h-4 w-4 text-neon-purple" /> وكلاء الدفعة على الشاشة ({DASHBOARD_AGENTS.length})
          <span className="mr-auto font-mono text-[9px] text-neon-purple">{EXTENDED_BATCH.cycles} داخل {EXTENDED_BATCH.slots} · {COUNTS.cycles} بالضبط</span>
        </div>
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
          {DASHBOARD_AGENTS.map((a) => (
            <div key={a.id} className="rounded-lg border border-border-secondary bg-bg-tertiary p-2">
              <div className="font-mono text-[10px] text-neon-purple">{a.id} · {a.slot}</div>
              <div className="text-[11px] font-bold text-text-primary">{a.name}</div>
              <div className="text-[9px] text-text-secondary">{a.task}</div>
              <div className="mt-1 truncate font-mono text-[8px] text-text-muted" dir="auto">{a.report}</div>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
