"""T9 (PLAN_MASTER, ق19.6) — NEXUS_DATA_URL من إعداد مركزي واحد + فحص مبكر.

كل خدمة تقرأ عنوان nexus-data من هذه الوحدة (مصدر واحد)، مع فحص startup
يفشل مبكراً إذا كان الإعداد متعارضاً أو مجهولاً في وضع الإنتاج.

2026-12-10 — ``service_url()``: نفس المبدأ لبقية الخدمات. أدوات
``nexus-agents`` كانت تستخدم ``http://localhost:800N`` كقيمة افتراضية، بينما
المنافذ الحقيقية ``90NN`` (``shared.constants.SERVICE_PORTS``). بلا
``NEXUS_*_URL`` في ``.env`` صار كل نداء أخبار/ميزات يذهب إلى منفذ ميت:

* ``fetch_news`` / ``get_sentiment`` / ``get_calendar`` ترجع فارغاً بصمت،
* ``finbert_score`` يسقط إلى تحميل transformers **داخل event loop**، ما جمّد
  uvicorn ~80 ثانية (``GET /health`` على :9004 أخذ 83.5s في 2026-12-10).

override عبر env يبقى له الأولوية؛ وإلا فالمنفذ من ``SERVICE_PORTS``.
"""
from __future__ import annotations

import os

from shared.constants import SERVICE_PORTS

__all__ = ["data_service_url", "service_url"]


def data_service_url(*, required: bool = False) -> str:
    """عنوان nexus-data — المصدر الوحيد في النظام.

    الأولوية: env NEXUS_DATA_URL → default من جدول المنافذ.
    ``required=True`` (فحص startup): يرفض فشلاً مبكراً إذا كانت قيمة env
    صراحةً فارغة/متهالكة (بدون بروتوكول، أو 0.0.0.0 كمستهلك).
    """
    raw = os.getenv("NEXUS_DATA_URL", "").strip()
    if raw and required:
        if not raw.startswith(("http://", "https://")):
            raise SystemExit(
                f"ق19.6: NEXUS_DATA_URL غير صالح ({raw!r}) — يجب أن يبدأ بـ http(s)://"
            )
        if "://0.0.0.0" in raw:
            raise SystemExit("ق19.6: NEXUS_DATA_URL يشير إلى 0.0.0.0 — غير صالح كمستهلك")
        return raw.rstrip("/")
    if raw:
        return raw.rstrip("/")
    return f"http://127.0.0.1:{SERVICE_PORTS.get('nexus-data', 9001)}"


def service_url(env_var: str, service: str, *, default_host: str = "127.0.0.1") -> str:
    """عنوان خدمة داخلية: env ``env_var`` أولاً، وإلا منفذها من ``SERVICE_PORTS``.

    ``service`` يجب أن يكون مفتاحاً في ``SERVICE_PORTS`` حتى لا ينفصل المنفذ
    المكتوب في الكود عن المنفذ الفعلي مرة أخرى.
    """
    override = (os.getenv(env_var) or "").strip()
    if override:
        return override.rstrip("/")
    try:
        port = SERVICE_PORTS[service]
    except KeyError as exc:  # pragma: no cover - programming error
        raise KeyError(f"unknown service {service!r}; add it to SERVICE_PORTS") from exc
    return f"http://{default_host}:{port}"
