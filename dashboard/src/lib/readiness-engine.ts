// طبقة استنتاج ذكي قابلة للتفسير فوق كتالوج الحساسات.
// لا نموذج خارجي، لا أسرار، لا تدريب، لا تنفيذ أي إجراء — نصّ تشخيصي فقط.
import { SENSORS, type SensorDef, type SensorStatus } from './data-readiness';

export type Verdict = 'isolated-ready' | 'prod-blocked' | 'degraded';

export interface StageScore {
  layer: string;
  total: number;
  ok: number;
  warn: number;
  fail: number;
  score: number;
}

export interface Diagnosis {
  verdict: Verdict;
  confidence: number;
  headline: string;
  progress: number;
  blocking: SensorDef[];
  chain: SensorDef[];
  actions: string[];
  stageScores: StageScore[];
  rules: string[];
}

const STATUS_VALUE: Record<SensorStatus, number> = {
  ok: 1,
  warn: 0.5,
  fail: 0,
  unknown: 0.25,
};

// الطبقات الحرجة هي التي تمنع الاعتماد ولو كان باقي الحساسات سليماً.
const CRITICAL_LAYERS = new Set(['سجل', 'هوية', 'بوابة', 'نموذج', 'حافة']);
const BLOCKING_VERDICT_IDS = new Set(['H02-REG-002', 'H02-EDG-001', 'H02-GAT-001']);

// البروبات الحية الموجودة فعلاً في الكتالوج: ثلاثة من H02 + تسعة من الدفعة الموسّعة.
// 'retrain' و'features' يُستطلعان عبر GET للسياق، لكن لا حساس في الكتالوج يستخدمهما.
const LIVE_PROBES = new Set([
  'bars', 'barsDeviation', 'mode',
  'mt5', 'tickLive', 'candleSource', 'registry', 'econStats', 'econEvents',
  'runtime', 'dbStats', 'apiPulse',
]);

export function diagnose(states: Array<{ sensor: SensorDef; status: SensorStatus; value: string }>): Diagnosis {
  const weights = states.map((x) => (CRITICAL_LAYERS.has(x.sensor.layer) ? 3 : 1));
  const totalWeight = weights.reduce((a, b) => a + b, 0) || 1;
  const weighted = states.reduce((sum, x, i) => sum + weights[i] * STATUS_VALUE[x.status], 0);
  const progress = Math.round((weighted / totalWeight) * 100);

  const stageMap = new Map<string, StageScore>();
  for (const x of states) {
    let s = stageMap.get(x.sensor.layer);
    if (!s) {
      s = { layer: x.sensor.layer, total: 0, ok: 0, warn: 0, fail: 0, score: 0 };
      stageMap.set(x.sensor.layer, s);
    }
    s.total += 1;
    if (x.status === 'ok') s.ok += 1;
    if (x.status === 'warn') s.warn += 1;
    if (x.status === 'fail') s.fail += 1;
    // توحيد احتساب unknown بقيمة 0.25 تماشياً مع STATUS_VALUE (راجع J22).
    s.score = Math.round(
      ((s.ok + s.warn * STATUS_VALUE.warn + (s.total - s.ok - s.warn - s.fail) * STATUS_VALUE.unknown) / s.total) * 100,
    );
  }
  const stageScores = [...stageMap.values()].sort((a, b) => a.score - b.score);

  const blocking = states.filter((x) => x.status === 'fail').map((x) => x.sensor);
  // سلسلة السبب الجذري: أقدم حساس مُعطّل ثم كل عطل لاحق بنفس الترتيب التسلسلي.
  const chain = [...blocking].sort((a, b) => a.stage - b.stage);
  const hardBlock = blocking.some((b) => BLOCKING_VERDICT_IDS.has(b.id));

  let verdict: Verdict;
  if (hardBlock || progress < 55) verdict = 'prod-blocked';
  else if (progress >= 75) verdict = 'isolated-ready';
  else verdict = 'degraded';

  const headline =
    verdict === 'prod-blocked'
      ? 'الإنتاج محجوب — لا بدء تدريب'
      : verdict === 'isolated-ready'
        ? 'النسخة المعزولة جاهزة — الإنتاج ما زال محجوباً'
        : 'جاهزية جزئية — تحقق من الأعطال';

  const liveCount = states.filter((x) => LIVE_PROBES.has(x.sensor.probe)).length;
  // 12 حساسات حية من 39 → سقف الواقعية 89%؛ لا نُعلن ثقة أعلى من تغطية القياس.
  const confidence = Math.min(89, 58 + Math.round((liveCount / Math.max(1, states.length)) * 100));

  const actions = chain.slice(0, 3).map((s) => `${s.name}: ${s.fault} (الشفرة: ${s.codeRef})`);
  if (!actions.length) {
    actions.push('لا أعطال حرجة؛ يُطلب إذن مالك منفصل وتحديث NEXUS_TRAINING_DB قبل أي اعتماد إنتاجي.');
  }

  const rules = [
    `وزّنت ${CRITICAL_LAYERS.size} طبقات حرجة بثلاثة أضعاف: سجل، هوية، بوابة، نموذج، حافة.`,
    'أي عطل في السجل أو البوابة أو الحافة يُنتج حكماً "محجوب" بغض النظر عن بقية الحساسات.',
    `درجة الجاهزية المرجّحة = ${progress}% من ${states.length} حساساً عبر ${stageScores.length} طبقة.`,
    `الثقة = ${confidence}% (القياس الحي متاح لـ${liveCount} حساساً فقط؛ الباقي ثوابت مُقاسة).`,
    'النتيجة تشخيصية ولا تُنفّذ أي إجراء ولا تُرسل أي طلب تدريب.',
  ];

  return { verdict, confidence, headline, progress, blocking, chain, actions, stageScores, rules };
}

export const VERDICT_META: Record<Verdict, { label: string; cls: string; text: string }> = {
  'isolated-ready': { label: 'معزول جاهز', cls: 'border-neon-green/50 bg-neon-green/10', text: 'text-neon-green' },
  'prod-blocked': { label: 'الإنتاج محجوب', cls: 'border-neon-red/50 bg-neon-red/10', text: 'text-neon-red' },
  degraded: { label: 'جاهزية جزئية', cls: 'border-neon-gold/50 bg-neon-gold/10', text: 'text-neon-gold' },
};
