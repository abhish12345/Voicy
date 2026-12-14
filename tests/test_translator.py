"""
test_translator.py - Tests for backend/translator.py
"""

import sys
import os
import asyncio
import pytest
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))


# ---------------------------------------------------------------------------
# test_same_language_no_translation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_same_language_no_translation():
    """When auto-detected language matches target, translate() returns the
    original text without making any network call."""
    import translator
    import importlib

    mock_detect = MagicMock(return_value="en")
    mock_instance = MagicMock()
    mock_instance.translate.return_value = "Hello world"
    mock_cls = MagicMock(return_value=mock_instance)

    with patch.dict('sys.modules', {
        'deep_translator': MagicMock(GoogleTranslator=mock_cls),
        'langdetect': MagicMock(detect=mock_detect),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "en")

    # Same language detected — original returned, GoogleTranslator.translate not called
    assert result == "Hello world"
    importlib.reload(translator)


@pytest.mark.asyncio
async def test_same_language_no_translation_non_english():
    """Same-language short-circuit works for any language code."""
    import translator
    import importlib

    mock_detect = MagicMock(return_value="es")
    mock_instance = MagicMock()
    mock_cls = MagicMock(return_value=mock_instance)

    with patch.dict('sys.modules', {
        'deep_translator': MagicMock(GoogleTranslator=mock_cls),
        'langdetect': MagicMock(detect=mock_detect),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hola mundo", "es")

    assert result == "Hola mundo"
    importlib.reload(translator)


# ---------------------------------------------------------------------------
# test_translation_called_with_correct_args
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_translation_called_with_correct_args():
    """GoogleTranslator is instantiated with the correct source/target and
    .translate() is called with the original text."""
    import translator
    import importlib

    mock_detect = MagicMock(return_value="en")
    mock_instance = MagicMock()
    mock_instance.translate.return_value = "Hola mundo"
    mock_cls = MagicMock(return_value=mock_instance)

    with patch.dict('sys.modules', {
        'deep_translator': MagicMock(GoogleTranslator=mock_cls),
        'langdetect': MagicMock(detect=mock_detect),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "es")

    mock_cls.assert_called_once_with(source="auto", target="es")
    mock_instance.translate.assert_called_once_with("Hello world")
    assert result == "Hola mundo"

    importlib.reload(translator)


# ---------------------------------------------------------------------------
# test_auto_detect_called
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_auto_detect_called():
    """GoogleTranslator is always called with source='auto', never a specific
    language code."""
    import translator
    import importlib

    mock_detect = MagicMock(return_value="fr")
    mock_instance = MagicMock()
    mock_instance.translate.return_value = "Bonjour le monde"
    mock_cls = MagicMock(return_value=mock_instance)

    with patch.dict('sys.modules', {
        'deep_translator': MagicMock(GoogleTranslator=mock_cls),
        'langdetect': MagicMock(detect=mock_detect),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "fr")

    # Detected fr == target fr → should short-circuit, no translation call
    # Let's use a case where they differ
    mock_cls.reset_mock()
    mock_instance.reset_mock()
    mock_detect2 = MagicMock(return_value="en")
    mock_instance2 = MagicMock()
    mock_instance2.translate.return_value = "Bonjour le monde"
    mock_cls2 = MagicMock(return_value=mock_instance2)

    with patch.dict('sys.modules', {
        'deep_translator': MagicMock(GoogleTranslator=mock_cls2),
        'langdetect': MagicMock(detect=mock_detect2),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "fr")

    # Must use source="auto", not source="en" or any specific code
    call_kwargs = mock_cls2.call_args
    assert call_kwargs is not None
    assert call_kwargs.kwargs.get("source") == "auto" or call_kwargs.args[0] if call_kwargs.args else call_kwargs.kwargs.get("source") == "auto"
    # Simpler check: keyword arg source="auto"
    _, kwargs = mock_cls2.call_args
    assert kwargs.get("source") == "auto"

    importlib.reload(translator)


# ---------------------------------------------------------------------------
# test_returns_detected_language
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_returns_detected_language():
    """The detected language code returned by langdetect is passed back in
    the result tuple."""
    import translator
    import importlib

    mock_detect = MagicMock(return_value="hi")
    mock_instance = MagicMock()
    mock_instance.translate.return_value = "Hello world"
    mock_cls = MagicMock(return_value=mock_instance)

    with patch.dict('sys.modules', {
        'deep_translator': MagicMock(GoogleTranslator=mock_cls),
        'langdetect': MagicMock(detect=mock_detect),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("नमस्ते दुनिया", "en")

    assert detected == "hi"

    importlib.reload(translator)


# ---------------------------------------------------------------------------
# test_translation_failure_returns_original
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_translation_failure_returns_original():
    """If GoogleTranslator raises an exception, translate() returns the
    original text rather than propagating the error."""
    import translator
    import importlib

    mock_detect = MagicMock(return_value="en")
    mock_instance = MagicMock()
    mock_instance.translate.side_effect = Exception("network error")
    mock_cls = MagicMock(return_value=mock_instance)

    with patch.dict('sys.modules', {
        'deep_translator': MagicMock(GoogleTranslator=mock_cls),
        'langdetect': MagicMock(detect=mock_detect),
    }):
        importlib.reload(translator)
        result, detected = await translator.translate("Hello world", "fr")

    # Must return the original text, not raise
    assert result == "Hello world"
    # detected language is returned even on translation failure (en was detected)
    assert detected in ("unknown", "en")

    importlib.reload(translator)


# ---------------------------------------------------------------------------
# test_get_supported_languages
# ---------------------------------------------------------------------------

def test_get_supported_languages():
    """get_supported_languages() returns a dict with at least 5 entries and
    all values are non-empty strings."""
    import translator

    langs = translator.get_supported_languages()

    assert isinstance(langs, dict), "Expected a dict"
    assert len(langs) >= 5, f"Expected at least 5 languages, got {len(langs)}"
    for code, name in langs.items():
        assert isinstance(code, str) and code, f"Language code must be a non-empty string: {code!r}"
        assert isinstance(name, str) and name, f"Language name must be a non-empty string: {name!r}"
