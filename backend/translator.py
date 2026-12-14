"""
translator.py - Multilingual translation for Voicy.

Pipeline: incoming text → GoogleTranslator (deep-translator, source="auto") → translated text → TTS
Language detection via langdetect.
On any failure the original text is returned so the TTS pipeline never crashes.

Rate-limit handling:
- LRU cache: identical (text, target_lang) pairs are never re-sent to Google
- On rate-limit error: one retry after a 1-second backoff
- Timeout: 5 seconds (increased from 3s to accommodate retries)
"""

import asyncio
import logging
from functools import lru_cache

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Supported languages (target languages only)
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
# Translation cache — avoids repeat API calls for identical inputs
# ---------------------------------------------------------------------------

@lru_cache(maxsize=256)
def _cached_translate(text: str, target_lang: str) -> tuple[str, str]:
    """
    Cached synchronous translation.
    Returns (translated_text, detected_language_code).
    Result is cached by (text, target_lang) so repeated phrases never hit Google again.
    """
    try:
        from langdetect import detect  # type: ignore
        detected_lang = detect(text)
    except Exception:
        detected_lang = "unknown"

    # If target is not supported, return original unchanged
    if target_lang not in SUPPORTED_LANGUAGES:
        return text, detected_lang

    # If detected source matches target, skip translation
    detected_base = detected_lang.lower().replace("-", "")
    target_base = target_lang.lower().replace("-", "")
    if detected_base == target_base:
        return text, detected_lang

    from deep_translator import GoogleTranslator  # type: ignore
    translated = GoogleTranslator(source="auto", target=target_lang).translate(text)
    return translated, detected_lang


def _translate_sync(text: str, target_lang: str) -> tuple[str, str]:
    """
    Synchronous translation with rate-limit retry.
    Tries the cache first. On rate-limit error, waits 1s and retries once.
    On any other error, returns original text.
    Runs in a thread executor from the async wrapper.
    """
    import time

    try:
        return _cached_translate(text, target_lang)
    except Exception as exc:
        exc_str = str(exc).lower()
        is_rate_limit = "too many requests" in exc_str or "429" in exc_str

        if is_rate_limit:
            logger.warning(
                "Translation rate-limited (target=%s) — retrying after 1s.", target_lang
            )
            # Evict the failed cache entry so retry goes through
            _cached_translate.cache_clear()
            time.sleep(1.0)
            try:
                return _cached_translate(text, target_lang)
            except Exception as retry_exc:
                logger.warning(
                    "Translation retry failed (target=%s): %s — using original text.",
                    target_lang, retry_exc,
                )
                return text, "unknown"
        else:
            logger.warning(
                "Translation failed (target=%s): %s — using original text.",
                target_lang, exc,
            )
            return text, "unknown"


async def translate(text: str, target_lang: str) -> tuple[str, str]:
    """
    Translate *text* to *target_lang* with automatic source language detection.

    Returns a tuple ``(translated_text, detected_language_code)``.

    - Checks LRU cache first — no API call for repeated phrases.
    - On rate-limit: one retry after 1-second backoff.
    - Timeout: 5 seconds total (covers initial call + 1s wait + retry).
    - On any exception, returns ``(text, "unknown")`` — never crashes.
    """
    if target_lang == "auto" or target_lang not in SUPPORTED_LANGUAGES:
        return text, "unknown"

    loop = asyncio.get_event_loop()
    try:
        translated, detected = await asyncio.wait_for(
            loop.run_in_executor(None, _translate_sync, text, target_lang),
            timeout=5.0,
        )
        return translated, detected
    except asyncio.TimeoutError:
        logger.warning(
            "Translation timed out (target=%s) — using original text.", target_lang
        )
        return text, "unknown"
    except Exception as exc:
        logger.warning(
            "Translation failed (target=%s): %s — using original text.", target_lang, exc
        )
        return text, "unknown"


def get_supported_languages() -> dict[str, str]:
    """Return the dict of supported language codes → human-readable names."""
    return SUPPORTED_LANGUAGES
