"""
translator.py - Multilingual translation for Voicy.

Pipeline: incoming text → GoogleTranslator (deep-translator, source="auto") → translated text → TTS
Language detection via langdetect.
On any failure the original text is returned so the TTS pipeline never crashes.
"""

import asyncio
import logging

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


def _translate_sync(text: str, target_lang: str) -> tuple[str, str]:
    """Synchronous translation with auto source detection.

    Returns (translated_text, detected_language_code).
    Runs in a thread executor from the async wrapper.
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
    # Normalise zh-cn / zh-CN comparison
    detected_base = detected_lang.lower().replace("-", "")
    target_base = target_lang.lower().replace("-", "")
    if detected_base == target_base:
        return text, detected_lang

    try:
        from deep_translator import GoogleTranslator  # type: ignore

        translated = GoogleTranslator(source="auto", target=target_lang).translate(text)
        return translated, detected_lang
    except Exception as exc:
        logger.warning("Translation failed (target=%s): %s — using original text.", target_lang, exc)
        return text, "unknown"


async def translate(text: str, target_lang: str) -> tuple[str, str]:
    """
    Translate *text* to *target_lang* with automatic source language detection.

    Returns a tuple ``(translated_text, detected_language_code)``.

    - If *target_lang* is ``"auto"`` or not in SUPPORTED_LANGUAGES, returns
      ``(text, "unknown")`` without making any network call.
    - Runs the synchronous deep-translator call in a thread executor so it
      does not block the asyncio event loop.
    - On any exception, returns ``(text, "unknown")`` — never crashes.
    """
    if target_lang == "auto" or target_lang not in SUPPORTED_LANGUAGES:
        return text, "unknown"

    loop = asyncio.get_event_loop()
    try:
        translated, detected = await asyncio.wait_for(
            loop.run_in_executor(None, _translate_sync, text, target_lang),
            timeout=3.0,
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
