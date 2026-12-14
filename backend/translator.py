"""
translator.py - Multilingual translation for Voicy.

Pipeline: incoming text → auto-detect → MyMemoryTranslator (primary) →
          GoogleTranslator (fallback) → translated text → TTS

Engine choice:
- MyMemoryTranslator: proper API, no rate-limit issues for normal use,
  5000 words/day free tier, no API key needed. Uses locale codes (en-GB etc.)
- GoogleTranslator: unofficial scraping, rate-limits aggressively — used
  as fallback only, with 1s throttle between calls.

On any failure: return original text — TTS pipeline never crashes.
"""

import asyncio
import logging
import time
from functools import lru_cache

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Supported languages
# Language codes for MyMemory use locale format (en-GB, ar-SA etc.)
# Google uses simple codes (en, ar etc.)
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

# MyMemory locale codes for each language
_MYMEMORY_CODES: dict[str, str] = {
    "en":    "en-GB",
    "es":    "es-ES",
    "fr":    "fr-FR",
    "de":    "de-DE",
    "hi":    "hi-IN",
    "ja":    "ja-JP",
    "zh-CN": "zh-CN",
    "ar":    "ar-SA",
    "pt":    "pt-PT",
    "it":    "it-IT",
}

# ---------------------------------------------------------------------------
# Google throttle (fallback only)
# ---------------------------------------------------------------------------

_last_google_call: float = 0.0
_GOOGLE_MIN_INTERVAL: float = 1.0  # 1s between Google calls when used as fallback


def _google_throttle() -> None:
    global _last_google_call
    now = time.monotonic()
    wait = _GOOGLE_MIN_INTERVAL - (now - _last_google_call)
    if wait > 0:
        time.sleep(wait)
    _last_google_call = time.monotonic()


# ---------------------------------------------------------------------------
# Language detection (cached — no network call)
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
# Translation — MyMemory primary, Google fallback, both cached
# ---------------------------------------------------------------------------

@lru_cache(maxsize=256)
def _mymemory_translate(text: str, source_locale: str, target_locale: str) -> str:
    """MyMemory translation. Cached by (text, source, target)."""
    from deep_translator import MyMemoryTranslator  # type: ignore
    return MyMemoryTranslator(source=source_locale, target=target_locale).translate(text)


@lru_cache(maxsize=256)
def _google_translate(text: str, target_lang: str) -> str:
    """Google translation (fallback). Throttled + cached."""
    _google_throttle()
    from deep_translator import GoogleTranslator  # type: ignore
    return GoogleTranslator(source="auto", target=target_lang).translate(text)


def _translate_sync(text: str, target_lang: str) -> tuple[str, str]:
    """
    Translate text to target_lang. Returns (translated_text, detected_lang).
    Tries MyMemory first, then Google as fallback.
    Never raises.
    """
    # Guard: 5000-char hard limit — truncate safely
    if len(text) > 4500:
        logger.warning("Text too long (%d chars) — truncating to 4500.", len(text))
        text = text[:4500]

    # Detect source language (cached, no network)
    detected_lang = _detect_language(text)

    # Skip if target not supported
    if target_lang not in SUPPORTED_LANGUAGES:
        return text, detected_lang

    # Skip if detected source matches target
    detected_base = detected_lang.lower().replace("-", "")
    target_base = target_lang.lower().replace("-", "")
    if detected_base == target_base:
        return text, detected_lang

    # --- Primary: MyMemoryTranslator (only when source locale is known) ---
    source_locale = _MYMEMORY_CODES.get(detected_lang)
    if source_locale:
        try:
            target_locale = _MYMEMORY_CODES.get(target_lang, _MYMEMORY_CODES["en"])
            translated = _mymemory_translate(text, source_locale, target_locale)
            if translated and translated.strip():
                return translated, detected_lang
        except Exception as exc:
            logger.warning(
                "MyMemory failed (target=%s): %s — trying Google fallback.", target_lang, exc
            )
    else:
        logger.info(
            "Detected language %r not in MyMemory map — using Google auto-detect.", detected_lang
        )

    # --- Fallback: GoogleTranslator ---
    try:
        translated = _google_translate(text, target_lang)
        if translated and translated.strip():
            return translated, detected_lang
    except Exception as exc:
        logger.warning(
            "Google fallback also failed (target=%s): %s — using original.", target_lang, exc
        )

    return text, detected_lang


# ---------------------------------------------------------------------------
# Async public entry point
# ---------------------------------------------------------------------------

async def translate(text: str, target_lang: str) -> tuple[str, str]:
    """
    Translate *text* to *target_lang* with automatic source language detection.

    Returns ``(translated_text, detected_language_code)``.

    - Cache hit: returns instantly, no network call.
    - MyMemory primary (proper API, no rate limits for normal use).
    - Google fallback (throttled to 1s between calls).
    - Any failure: returns original text — never crashes.
    """
    if not text or not text.strip():
        return text, "unknown"

    if target_lang == "auto" or target_lang not in SUPPORTED_LANGUAGES:
        return text, "unknown"

    loop = asyncio.get_event_loop()
    try:
        translated, detected = await asyncio.wait_for(
            loop.run_in_executor(None, _translate_sync, text, target_lang),
            timeout=10.0,
        )
        return translated, detected
    except asyncio.TimeoutError:
        logger.warning("Translation timed out (target=%s) — using original.", target_lang)
        return text, "unknown"
    except Exception as exc:
        logger.warning("Translation error (target=%s): %s — using original.", target_lang, exc)
        return text, "unknown"


def get_supported_languages() -> dict[str, str]:
    """Return supported language codes → human-readable names."""
    return SUPPORTED_LANGUAGES
