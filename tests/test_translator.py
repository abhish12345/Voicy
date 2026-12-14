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
    """When source == target, translate() returns the original text without
    making any network call."""
    import translator

    result = await translator.translate("Hello world", "en", "en")
    assert result == "Hello world"


@pytest.mark.asyncio
async def test_same_language_no_translation_non_english():
    """Same-language short-circuit works for any language code."""
    import translator

    result = await translator.translate("Hola mundo", "es", "es")
    assert result == "Hola mundo"


# ---------------------------------------------------------------------------
# test_translation_called_with_correct_args
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_translation_called_with_correct_args():
    """GoogleTranslator is instantiated with the correct source/target and
    .translate() is called with the original text."""
    import translator

    mock_instance = MagicMock()
    mock_instance.translate.return_value = "Hola mundo"
    mock_cls = MagicMock(return_value=mock_instance)

    with patch.dict('sys.modules', {'deep_translator': MagicMock(GoogleTranslator=mock_cls)}):
        # Reload so the patched module is picked up inside _translate_sync
        import importlib
        importlib.reload(translator)

        result = await translator.translate("Hello world", "en", "es")

    mock_cls.assert_called_once_with(source="en", target="es")
    mock_instance.translate.assert_called_once_with("Hello world")
    assert result == "Hola mundo"

    # Reload again to restore the real module state for subsequent tests
    importlib.reload(translator)


# ---------------------------------------------------------------------------
# test_translation_failure_returns_original
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_translation_failure_returns_original():
    """If GoogleTranslator raises an exception, translate() returns the
    original text rather than propagating the error."""
    import translator

    mock_instance = MagicMock()
    mock_instance.translate.side_effect = Exception("network error")
    mock_cls = MagicMock(return_value=mock_instance)

    with patch.dict('sys.modules', {'deep_translator': MagicMock(GoogleTranslator=mock_cls)}):
        import importlib
        importlib.reload(translator)

        result = await translator.translate("Hello world", "en", "fr")

    # Must return the original text, not raise
    assert result == "Hello world"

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
