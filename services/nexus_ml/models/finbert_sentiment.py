"""
FinBERT-based news sentiment scorer.

Wraps the ProsusAI/finbert transformer for financial headline sentiment
analysis with result caching to avoid redundant GPU/CPU inference.
"""
from __future__ import annotations

import hashlib
import logging
from collections import OrderedDict
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_FINBERT_MODEL = "ProsusAI/finbert"
_MAX_CACHE_SIZE = 4096
_REQUIRED_CACHE_FILES = ("config.json", "vocab.txt")
_WEIGHT_FILES = ("model.safetensors", "pytorch_model.bin")


class FinBERTSentiment:
    """Lazy-loaded FinBERT pipeline with LRU caching."""

    def __init__(
        self,
        model_name: str = _FINBERT_MODEL,
        device: int = -1,
        max_cache: int = _MAX_CACHE_SIZE,
    ) -> None:
        self._model_name = model_name
        self._device = device
        self._pipeline: Any = None
        self._cache: OrderedDict[str, dict[str, float]] = OrderedDict()
        self._max_cache = max_cache
        self._load_error: str | None = None
        self._last_score: dict[str, float] | None = None
        self._last_text: str | None = None

    # ── Lazy init ─────────────────────────────────────────────────────────

    def _ensure_pipeline(self) -> bool:
        if self._pipeline is not None:
            return True
        if not self.is_configured:
            self._load_error = "FinBERT weights absent from local HF cache"
            logger.warning("%s", self._load_error)
            return False
        try:
            from transformers import pipeline
            self._pipeline = pipeline(
                "sentiment-analysis",
                model=self._model_name,
                tokenizer=self._model_name,
                device=self._device,
                top_k=None,
                truncation=True,
                max_length=512,
                model_kwargs={"local_files_only": True},
            )
            self._load_error = None
            logger.info("FinBERT pipeline loaded (%s, device=%s)", self._model_name, self._device)
            return True
        except Exception as exc:
            self._load_error = f"{type(exc).__name__}: {exc}"
            logger.error("Failed to load FinBERT pipeline from local cache", exc_info=True)
            return False

    # ── Single text scoring ───────────────────────────────────────────────

    def score_text(self, text: str) -> dict[str, float]:
        """Score a single headline / text fragment.

        Returns {"positive": p, "negative": n, "neutral": u, "compound": c}
        where compound = positive − negative ∈ [-1, 1].
        """
        key = self._cache_key(text)
        if key in self._cache:
            self._cache.move_to_end(key)
            result = self._cache[key]
            self._last_score = dict(result)
            self._last_text = text
            return result

        if not self._ensure_pipeline():
            return {}
        raw = self._pipeline(text)[0]  # list of {label, score}
        result = self._parse_raw(raw)
        self._put_cache(key, result)
        self._last_score = dict(result)
        self._last_text = text
        return result

    # ── Batch scoring ─────────────────────────────────────────────────────

    def score_batch(self, texts: list[str]) -> list[dict[str, float]]:
        results: list[dict[str, float]] = []
        uncached_texts: list[str] = []
        uncached_indices: list[int] = []

        for i, text in enumerate(texts):
            key = self._cache_key(text)
            if key in self._cache:
                self._cache.move_to_end(key)
                results.append(self._cache[key])
            else:
                results.append({})
                uncached_texts.append(text)
                uncached_indices.append(i)

        if uncached_texts:
            if not self._ensure_pipeline():
                for i in uncached_indices:
                    results[i] = {}
                return results
            batch_raw = self._pipeline(uncached_texts)
            for idx, raw in zip(uncached_indices, batch_raw):
                parsed = self._parse_raw(raw)
                results[idx] = parsed
                self._put_cache(self._cache_key(texts[idx]), parsed)

        if results:
            for i in range(len(results) - 1, -1, -1):
                if results[i]:
                    self._last_score = dict(results[i])
                    self._last_text = texts[i]
                    break
        return results

    # ── Internals ─────────────────────────────────────────────────────────

    @staticmethod
    def _parse_raw(raw: list[dict[str, Any]]) -> dict[str, float]:
        scores = {"positive": 0.0, "negative": 0.0, "neutral": 0.0}
        for item in raw:
            label = item["label"].lower()
            if label in scores:
                scores[label] = float(item["score"])
        scores["compound"] = scores["positive"] - scores["negative"]
        return scores

    @staticmethod
    def _cache_key(text: str) -> str:
        return hashlib.md5(text.strip().lower().encode()).hexdigest()

    def _put_cache(self, key: str, value: dict[str, float]) -> None:
        self._cache[key] = value
        if len(self._cache) > self._max_cache:
            self._cache.popitem(last=False)

    def clear_cache(self) -> None:
        self._cache.clear()

    @property
    def cache_size(self) -> int:
        return len(self._cache)

    @property
    def is_loaded(self) -> bool:
        return self._pipeline is not None

    def _cached_file(self, filename: str) -> bool:
        """True only for a real file in the local HF cache — never touches network."""
        try:
            from huggingface_hub import try_to_load_from_cache

            path = try_to_load_from_cache(self._model_name, filename)
        except Exception:
            return False
        return isinstance(path, str) and Path(path).is_file()

    @property
    def is_configured(self) -> bool:
        """Local weights exist; no API key, no fit(), no network required."""
        return (
            all(self._cached_file(f) for f in _REQUIRED_CACHE_FILES)
            and any(self._cached_file(f) for f in _WEIGHT_FILES)
        )

    @property
    def load_error(self) -> str | None:
        return self._load_error

    @property
    def last_score(self) -> dict[str, float] | None:
        return dict(self._last_score) if self._last_score else None

    @property
    def last_text(self) -> str | None:
        return self._last_text
