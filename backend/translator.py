"""
translator.py - Multilingual translation for Voicy.

Pipeline: incoming text → GoogleTranslator (deep-translator) → translated text → TTS
Offline fallback via argostranslate when available (optional dependency).
On any failure the original text is returned so the TTS pipeline never crashes.
"""

import asyncio
import logging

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
# Optional argostranslate import
# ---------------------------------------------------------------------------

try:
    import argostranslate.package  # noqa: F401
    import argostranslate.translate as _argos_translate
    _ARGOS_AVAILABLE = True
except ImportError:
    _ARGOS_AVAILABLE = False


def _translate_sync(text: str, source_lang: str, target_lang: str) -> str:
    """Synchronous translation; run in a thread executor from the async wrapper.

    Tries deep-translator (GoogleTranslator) first. If argostranslate is
    installed and deep-translator fails, falls back to the offline engine.
    """
    try:
        from deep_translator import GoogleTranslator  # type: ignore

        gt = GoogleTranslator(source=source_lang, target=target_lang)
        return gt.translate(text)
    except Exception as exc:
        if _ARGOS_AVAILABLE:
            logger.info(
                "deep-translator failed (%s); trying argostranslate offline fallback.", exc
            )
            translated = _argos_translate.translate(text, source_lang, target_lang)
            if translated:
                return translated
        raise


async def translate(text: str, source_lang: str, target_lang: str) -> str:
    """
    Translate *text* from *source_lang* to *target_lang*.

    - Returns *text* unchanged when source == target.
    - Runs the synchronous deep-translator call in a thread executor so it
      does not block the asyncio event loop.
    - On any exception, logs a warning and returns the original *text* so
      the TTS pipeline always has something to speak.
    """
    if source_lang == target_lang:
        return text

    loop = asyncio.get_event_loop()
    try:
        translated = await asyncio.wait_for(
            loop.run_in_executor(None, _translate_sync, text, source_lang, target_lang),
            timeout=3.0,
        )
        return translated
    except asyncio.TimeoutError:
        logger.warning(
            "Translation timed out (source=%s, target=%s) — using original text.",
            source_lang,
            target_lang,
        )
        return text
    except Exception as exc:
        logger.warning(
            "Translation failed (source=%s, target=%s): %s — using original text.",
            source_lang,
            target_lang,
            exc,
        )
        return text


def get_supported_languages() -> dict[str, str]:
    """Return the dict of supported language codes → human-readable names."""
    return SUPPORTED_LANGUAGES
