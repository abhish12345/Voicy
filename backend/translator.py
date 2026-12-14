"""
translator.py - Multilingual translation for Voicy.

Pipeline: incoming text → auto-detect → GoogleTranslator → translated text → TTS

Rate-limit strategy:
- LRU cache (256 entries): identical (text, target) hits never reach Google
- Global throttle: minimum 300ms between any two Google API calls
- On rate-limit error: exponential backoff (2s, then 4s), then give up gracefully
- On any failure: return original text — TTS pipeline never crashes
"""

import logging
import time
from functools import lru_cache

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Supported languages
# ---------------------------------------------------------------------------

SUPPORTED_LANGUAGES: dict[str, str] = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "hi": "Hindi",
    "ja": "Japanese",
    "zh-CN": "Chinese (Simplified)",
    "ar": "Arabic",
    "pt": "Portuguese",
    "it": "Italian",
}

# ---------------------------------------------------------------------------
# Global throttle — enforces minimum gap between Google API calls
# ---------------------------------------------------------------------------

_last_api_call: float = 0.0
_MIN_INTERVAL: float = 0.35  # 350ms between calls → safely under 5/sec limit


def _throttle() -> None:
    """Sleep if needed to stay under Google's rate limit."""
    global _last_api_call
    now = time.monotonic()
    wait = _MIN_INTERVAL - (now - _last_api_call)
    if wait > 0:
        time.sleep(wait)
    _last_api_call = time.monotonic()


# ---------------------------------------------------------------------------
# Language detection (cached separately — no network call)
# ---------------------------------------------------------------------------

@lru_cache(maxsize=512)
def _detect_language(text: str) -> str:
    """Detect language of text. Cached — same text never re-detected."""
    try:
        from langdetect import detect  # type: ignore
        return detect(text)
    except Exception:
        return "unknown"


# ---------------------------------------------------------------------------
# Translation cache + throttled API call
# ---------------------------------------------------------------------------

@lru_cache(maxsize=256)
def _cached_google_translate(text: str, target_lang: str) -> str:
    """
    Call Google Translate with throttling. Cached by (text, target_lang).
    Raises on failure so caller can handle retries.
    """
    _throttle()
    from deep_translator import GoogleTranslator  # type: ignore
    return GoogleTranslator(source="auto", target=target_lang).translate(text)


def _translate_sync(text: str, target_lang: str) -> tuple[str, str]:
    """
    Full synchronous translation with language detection, caching, and
    exponential backoff on rate-limit errors.

    Returns (translated_text, detected_language_code).
    Never raises — returns (original, detected) on any failure.
    """
    # Guard: Google Translate hard limit is 5000 chars — truncate safely
    if len(text) > 4500:
        logger.warning(
            "Text too long for translation (%d chars) — truncating to 4500.", len(text)
        )
        text = text[:4500]

    # Detect language first (cached, no network)
    detected_lang = _detect_language(text)

    # Skip if target not supported
    if target_lang not in SUPPORTED_LANGUAGES:
        return text, detected_lang

    # Skip if detected source matches target
    detected_base = detected_lang.lower().replace("-", "")
    target_base = target_lang.lower().replace("-", "")
    if detected_base == target_base:
        return text, detected_lang

    # Try translation with exponential backoff on rate limits
    backoff_delays = [2.0, 4.0]  # two retries: wait 2s, then 4s

    for attempt, delay in enumerate([0] + backoff_delays, start=1):
        if delay > 0:
            logger.warning(
                "Translation rate-limited (target=%s) — waiting %.0fs before retry %d.",
                target_lang, delay, attempt,
            )
            time.sleep(delay)
            # Clear cache entry so retry makes a fresh call
            _cached_google_translate.cache_clear()

        try:
            translated = _cached_google_translate(text, target_lang)
            return translated, detected_lang
        except Exception as exc:
            exc_str = str(exc).lower()
            is_rate_limit = "too many requests" in exc_str or "429" in exc_str

            if is_rate_limit and attempt <= len(backoff_delays):
                continue  # will retry with next backoff delay
            else:
                logger.warning(
                    "Translation failed (target=%s) after %d attempt(s): %s — using original.",
                    target_lang, attempt, exc,
                )
                return text, detected_lang

    return text, detected_lang


# ---------------------------------------------------------------------------
# Async public entry point
# ---------------------------------------------------------------------------

import asyncio  # noqa: E402  (import after sync helpers)


async def translate(text: str, target_lang: str) -> tuple[str, str]:
    """
    Translate *text* to *target_lang* with automatic source language detection.

    Returns ``(translated_text, detected_language_code)``.

    - Cache hit: returns instantly, no network call.
    - Cache miss: throttled Google Translate call (≥350ms between calls).
    - Rate-limit: exponential backoff (2s + 4s), then returns original.
    - Any other failure: returns original text immediately.
    - Total timeout: 15 seconds (covers 2+4s backoff + network time).
    """
    if not text or not text.strip():
        return text, "unknown"

    if target_lang == "auto" or target_lang not in SUPPORTED_LANGUAGES:
        return text, "unknown"

    loop = asyncio.get_event_loop()
    try:
        translated, detected = await asyncio.wait_for(
            loop.run_in_executor(None, _translate_sync, text, target_lang),
            timeout=15.0,
        )
        return translated, detected
    except asyncio.TimeoutError:
        logger.warning(
            "Translation timed out after 15s (target=%s) — using original.", target_lang
        )
        return text, "unknown"
    except Exception as exc:
        logger.warning(
            "Translation error (target=%s): %s — using original.", target_lang, exc
        )
        return text, "unknown"


def get_supported_languages() -> dict[str, str]:
    """Return supported language codes → human-readable names."""
    return SUPPORTED_LANGUAGES
