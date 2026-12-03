/**
 * Central Arabic display dictionary for Nexus Trader.
 * Only display strings live here. API keys, Redis keys, event names, enums,
 * model names and numeric formats must never be translated.
 */

export const AR = {
  // Global / brand
  appTitle: 'Nexus Trader',
  appDescription: 'محطة تداول ذكية متعددة الوكلاء',
  demo: 'تجريبي',

  // Top navigation
  navTrading: 'التداول',
  navStrategies: 'الاستراتيجيات',
  navModels: 'النماذج',
  navCompare: 'المقارنة',
  navHistory: 'السجل',
  navDataImport: 'استيراد البيانات',
  navRoadmap: 'خارطة التطوير',
  navSettings: 'الإعدادات',
  navCapabilities: 'القدرات',

  // Mode / safety
  paperTrading: 'تداول ورقي',
  liveTrading: 'مباشر على MT5',
  killSwitchActive: 'تم تفعيل مفتاح الإيقاف — التداول متوقف',
  liveConfirmTitle: 'تفعيل التداول المباشر',
  liveConfirmBody:
    'سيتم التبديل إلى وضع LIVE. ستُنفَّذ أوامر الوكلاء بأموال حقيقية في MetaTrader 5.',
  liveConfirmNote1: 'تأكد من اتصال MT5 وتسجيل الدخول.',
  liveConfirmNote2: 'مفتاح الإيقاف يوقف التداول فورًا عند الحاجة.',
  cancel: 'إلغاء',
  confirmLive: 'تأكيد — الانتقال إلى LIVE',

  // Balance
  balance: 'الرصيد',
  equity: 'حقوق الملكية',

  // Dashboard sub-tabs
  tabOverview: 'نظرة عامة',
  tabPositions: 'المراكز',
  tabRisk: 'المخاطر',
  tabNews: 'الأخبار',
  tabAgents: 'الوكلاء',
  tabIntelligence: 'الذكاء',
  tabJournal: 'سجل الصفقات',
  tabBacktest: 'اختبار خلفي',
  tabConsole: 'الوحدة',

  // Login
  secureAccess: 'دخول آمن',
  username: 'اسم المستخدم',
  password: 'كلمة المرور',
  enterUsername: 'أدخل اسم المستخدم',
  enterPassword: 'أدخل كلمة المرور',
  signIn: 'تسجيل الدخول',
  signingIn: 'جارٍ تسجيل الدخول...',
  invalidCredentials: 'بيانات الدخول غير صحيحة',
  authFailed: 'تعذر تسجيل الدخول — تحقق من البيانات',
  authenticating: 'جارٍ التحقق من الهوية...',
  accessTerminal: 'دخول المحطة',
  encryptionFooter: 'محمي بتشفير من طرف إلى طرف',
  versionLine: 'Nexus Trader v2.0.0 — معمارية متعددة الوكلاء',
} as const;

export type TranslationKey = keyof typeof AR;

/** Translate a known display key. Unknown keys are returned unchanged. */
export function t(key: string): string {
  return (AR as Record<string, string>)[key] ?? key;
}

/** Stable numeric formatting for Arabic UI: digits stay LTR-readable. */
export function formatUsd(value: number): string {
  return value.toLocaleString('en-US', {
    style: 'currency',
    currency: 'USD',
    maximumFractionDigits: 2,
  });
}

export function formatTime(value: string | number | Date): string {
  return new Date(value).toLocaleTimeString('en-GB', { hour12: false });
}
