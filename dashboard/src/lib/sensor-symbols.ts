// batch_sensor_glyph_v2_20261128 — أدوات واقعية معبّرة لكل حساس/عائلة.
// قراءة فقط: لا بيانات جديدة، لا POST، لا DDL، لا تدريب. اللون يأتي من حالة الحساس.
import type { SensorDef, SensorStatus } from './data-readiness';

export type GlyphShape =
  | 'wave' | 'candle' | 'twinCandle' | 'counter' | 'gauge' | 'tickWave'
  | 'ecg' | 'apiBeat' | 'punch' | 'clock' | 'sieve' | 'server' | 'db'
  | 'lock' | 'seal' | 'sealBroken' | 'fingerprint' | 'split' | 'strongbox'
  | 'antenna' | 'badge' | 'notebook' | 'calendar' | 'pinCalendar' | 'layers'
  | 'cube';

export interface SymbolSpec {
  shape: GlyphShape;
  glyph: string;      // رمز نصي مختصر يظهر في وسيلة الإيضاح
  tint: string;       // لون العائلة (لا يلغي لون الحالة)
  meaning: string;    // المعنى بالعربية — تشخيصي فقط
}

const S = (shape: GlyphShape, glyph: string, tint: string, meaning: string): SymbolSpec => ({ shape, glyph, tint, meaning });

/** أولوية البروب: الوظيفة قبل الطبقة — أدوات واقعية بدل المربعات العامة. */
export const PROBE_SYMBOL: Partial<Record<string, SymbolSpec>> = {
  bars: S('counter', '123', 'var(--neon-cyan)', 'عدّاد شموع بنوافذ أرقام'),
  barsDeviation: S('twinCandle', '≈', 'var(--neon-gold)', 'شمعتان للمقارنة والانحراف'),
  ticks: S('tickWave', '∿', 'var(--neon-cyan)', 'موجة تيكات بنقاط لقطة'),
  tickLive: S('ecg', '♥', 'var(--neon-cyan)', 'نبض ECG لتدفق التيكات'),
  features: S('punch', '▦', 'var(--neon-purple)', 'بطاقة ميزات مثقوبة'),
  mode: S('badge', 'P', 'var(--neon-green)', 'وسام PAPER بثقب تعليق'),
  retrain: S('lock', '⚿', 'var(--neon-red)', 'قفل بوابة التدريب المحجوب'),
  mt5: S('antenna', '⌁', 'var(--neon-cyan)', 'هوائي MT5 بأقواس بث'),
  candleSource: S('candle', '▮', 'var(--neon-cyan)', 'شمعة بفتيل وجسم وظل'),
  registry: S('notebook', '▤', 'var(--neon-purple)', 'دفتر سجل بحلقات'),
  econStats: S('calendar', '▧', 'var(--neon-gold)', 'شبكة تقويم الإحصاء'),
  econEvents: S('pinCalendar', '⌖', 'var(--neon-gold)', 'تقويم بدبوس UTC'),
  dst: S('clock', '◷', 'var(--neon-gold)', 'ساعة بإبرتي صيف/شتاء'),
  quality: S('sieve', '▽', 'var(--neon-red)', 'غربال جودة بجزيئات'),
  runtime: S('server', '☰', 'var(--neon-cyan)', 'رف سيرفر بتسعة مصابيح'),
  dbStats: S('db', '▣', 'var(--neon-purple)', 'أسطوانات DuckDB مكدّسة'),
  apiPulse: S('apiBeat', '♥', 'var(--neon-green)', 'نبض ECG بأربع نقاط 200'),
};

/** الطبقة تُستخدم عندما يكون البروب static أو غير معروف. */
export const LAYER_SYMBOL: Record<string, SymbolSpec> = {
  'استيراد': S('counter', '123', 'var(--neon-cyan)', 'عدّاد استيراد الشموع'),
  'شموع': S('candle', '▮', 'var(--neon-cyan)', 'شمعة OHLC بفتيل وجسم'),
  'تكت': S('tickWave', '∿', 'var(--neon-cyan)', 'موجة تيكات متقطّعة'),
  'ميزات': S('punch', '▦', 'var(--neon-purple)', 'بطاقة ميزات مثقوبة'),
  'عقد': S('seal', '⌘', 'var(--neon-purple)', 'ختم عقد الهاش المعتمد'),
  'سجل': S('notebook', '▤', 'var(--neon-purple)', 'دفتر الاعتماد بحلقات'),
  'هوية': S('fingerprint', '◉', 'var(--neon-purple)', 'بصمة dataset_id/content_hash'),
  'تقسيمات': S('split', '⑂', 'var(--neon-gold)', 'خط زمني بفاصلَي train/val/test'),
  'بوابة': S('lock', '⚿', 'var(--neon-red)', 'قفل بوابة مسطّر بخط قطع'),
  'نموذج': S('layers', '◫', 'var(--neon-purple)', 'مصفوفة نموذج طبقية'),
  'حافة': S('sealBroken', '⛨', 'var(--neon-red)', 'ختم حافة مكسور — لا اعتماد'),
  'وضع': S('badge', 'P', 'var(--neon-green)', 'وسام PAPER فقط'),
  'أرشيف': S('strongbox', '▥', 'var(--neon-purple)', 'خزنة أرشيف بختم مزدوج'),
  'MT5': S('antenna', '⌁', 'var(--neon-cyan)', 'هوائي اتصال الوسيط'),
  'تقويم': S('calendar', '▧', 'var(--neon-gold)', 'شبكة تقويم الاقتصاد'),
  'توقيت': S('clock', '◷', 'var(--neon-gold)', 'ساعة إزاحة DST'),
  'جودة': S('sieve', '▽', 'var(--neon-red)', 'غربال شوائب الجودة'),
  'تشغيل': S('server', '☰', 'var(--neon-cyan)', 'رف تشغيل بـPID والخدمات'),
};

const FALLBACK = S('cube', '◇', 'var(--text-muted)', 'حساس غير مصنّف');

export function symbolFor(sensor: SensorDef): SymbolSpec {
  return PROBE_SYMBOL[sensor.probe] ?? LAYER_SYMBOL[sensor.layer] ?? FALLBACK;
}

/** وسم الحالة يبقى منفصلاً عن رمز المعنى. */
export const STATUS_SIGN: Record<SensorStatus, string> = {
  ok: '✓', warn: '!', fail: '×', unknown: '?',
};

export function layerGlyph(layer: string): SymbolSpec {
  return LAYER_SYMBOL[layer] ?? FALLBACK;
}
