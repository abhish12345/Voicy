"""
test_translator.py - Tests for backend/translator.py

Primary engine is now MyMemoryTranslator; GoogleTranslator is fallback only.
Tests mock both engines via sys.modules patching.
"""

import sys
import os
import asyncio
import pytest
from unittest.mock import patch, MagicMock, call

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))


def _make_deep_translator_mock(mymemory_result=None, mymemory_error=None,
                                google_result=None, google_error=None):
    """Build a mock deep_translator module with MyMemory and Google stubs."""
    mm_instance = MagicMock()
    if mymemory_error:
        mm_instance.translate.side_effect = mymemory_error
    else:
        mm_instance.translate.return_value = mymemory_result or "translated"
    mm_cls = MagicMock(return_value=mm_instance)

    g_instance = MagicMock()
    if google_error:
        g_instance.translate.side_effect = google_error
    else:
        g_instance.translate.return_value = google_result or "translated"
    g_cls = MagicMock(return_value=g_instance)

    mock_module = MagicMock()
    mock_module.MyMemoryTranslator = mm_cls
    mock_module.GoogleTranslator = g_cls
    return mock_module, mm_cls, mm_instance, g_cls, g_instance


# ---------------------------------------------------------------------------
# 1. Same language — no translation call at all
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_same_language_no_translation():
    """When detected language matches target, original text is returned
    without any network call."""
    import translator, importlib

    mock_dt, mm_cls, mm_inst, g_cls, g_inst = _make_deep_translator_mock()
    with patch.dict('sys.modules', {
        'deep_translator': mock_dt,
        'langdetect': MagicMock(detect=MagicMock(return_value="en")),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "en")

    assert result == "Hello world"
    mm_inst.translate.assert_not_called()
    g_inst.translate.assert_not_called()
    importlib.reload(translator)


@pytest.mark.asyncio
async def test_same_language_no_translation_non_english():
    """Same-language short-circuit works for any language code."""
    import translator, importlib

    mock_dt, mm_cls, mm_inst, g_cls, g_inst = _make_deep_translator_mock()
    with patch.dict('sys.modules', {
        'deep_translator': mock_dt,
        'langdetect': MagicMock(detect=MagicMock(return_value="es")),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hola mundo", "es")

    assert result == "Hola mundo"
    mm_inst.translate.assert_not_called()
    importlib.reload(translator)


# ---------------------------------------------------------------------------
# 2. MyMemoryTranslator is called as primary engine
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_translation_called_with_correct_args():
    """MyMemoryTranslator is called as the primary engine with locale codes."""
    import translator, importlib

    mock_dt, mm_cls, mm_inst, g_cls, g_inst = _make_deep_translator_mock(
        mymemory_result="Hola mundo"
    )
    with patch.dict('sys.modules', {
        'deep_translator': mock_dt,
        'langdetect': MagicMock(detect=MagicMock(return_value="en")),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "es")

    # MyMemory should be called with locale codes
    mm_cls.assert_called_once_with(source="en-GB", target="es-ES")
    mm_inst.translate.assert_called_once_with("Hello world")
    assert result == "Hola mundo"
    # Google should NOT be called (MyMemory succeeded)
    g_inst.translate.assert_not_called()
    importlib.reload(translator)


# ---------------------------------------------------------------------------
# 3. Auto-detect: source="auto" used for Google fallback
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_auto_detect_called():
    """When MyMemory fails, Google fallback uses source='auto'."""
    import translator, importlib

    mock_dt, mm_cls, mm_inst, g_cls, g_inst = _make_deep_translator_mock(
        mymemory_error=Exception("mymemory down"),
        google_result="Bonjour le monde",
    )
    with patch.dict('sys.modules', {
        'deep_translator': mock_dt,
        'langdetect': MagicMock(detect=MagicMock(return_value="en")),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "fr")

    # Google fallback must use source="auto"
    g_cls.assert_called_once_with(source="auto", target="fr")
    assert result == "Bonjour le monde"
    importlib.reload(translator)


# ---------------------------------------------------------------------------
# 4. Detected language returned in tuple
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_returns_detected_language():
    """The detected language code is returned as the second tuple element."""
    import translator, importlib

    mock_dt, mm_cls, mm_inst, g_cls, g_inst = _make_deep_translator_mock(
        mymemory_result="Hello world"
    )
    with patch.dict('sys.modules', {
        'deep_translator': mock_dt,
        'langdetect': MagicMock(detect=MagicMock(return_value="hi")),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("नमस्ते दुनिया", "en")

    assert detected == "hi"
    importlib.reload(translator)


# ---------------------------------------------------------------------------
# 5. Both engines fail → original text returned, no crash
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_translation_failure_returns_original():
    """If both MyMemory and Google fail, original text is returned gracefully."""
    import translator, importlib

    mock_dt, mm_cls, mm_inst, g_cls, g_inst = _make_deep_translator_mock(
        mymemory_error=Exception("mymemory error"),
        google_error=Exception("google error"),
    )
    with patch.dict('sys.modules', {
        'deep_translator': mock_dt,
        'langdetect': MagicMock(detect=MagicMock(return_value="en")),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "fr")

    # Must return the original text, not raise
    assert result == "Hello world"
    assert detected in ("unknown", "en")
    importlib.reload(translator)


# ---------------------------------------------------------------------------
# 6. Google fallback used when MyMemory fails
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_google_fallback_used_when_mymemory_fails():
    """When MyMemory raises, Google is tried as fallback."""
    import translator, importlib

    mock_dt, mm_cls, mm_inst, g_cls, g_inst = _make_deep_translator_mock(
        mymemory_error=Exception("mymemory unavailable"),
        google_result="مرحبا بالعالم",
    )
    with patch.dict('sys.modules', {
        'deep_translator': mock_dt,
        'langdetect': MagicMock(detect=MagicMock(return_value="en")),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "ar")

    assert result == "مرحبا بالعالم"
    g_inst.translate.assert_called_once()
    importlib.reload(translator)


# ---------------------------------------------------------------------------
# 7. get_supported_languages
# ---------------------------------------------------------------------------

def test_get_supported_languages():
    """Returns a dict with at least 5 entries, all non-empty strings."""
    import translator

    langs = translator.get_supported_languages()

    assert isinstance(langs, dict)
    assert len(langs) >= 5
    for code, name in langs.items():
        assert isinstance(code, str) and code
        assert isinstance(name, str) and name


@pytest.mark.asyncio
async def test_unknown_detected_language_uses_google_auto():
    """When langdetect returns an unsupported/unknown code, skip MyMemory and use Google auto-detect."""
    import translator, importlib

    mock_dt, mm_cls, mm_inst, g_cls, g_inst = _make_deep_translator_mock(
        google_result="Hello world"
    )
    with patch.dict('sys.modules', {
        'deep_translator': mock_dt,
        'langdetect': MagicMock(detect=MagicMock(return_value="ko")),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("안녕하세요", "en")

    assert result == "Hello world"
    assert detected == "ko"
    mm_inst.translate.assert_not_called()
    g_cls.assert_called_once_with(source="auto", target="en")
    importlib.reload(translator)
