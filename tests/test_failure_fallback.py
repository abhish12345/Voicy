"""
test_failure_fallback.py - Tests for TTS failure and fallback behavior.
"""

import sys
import os
import asyncio
import pytest

# Allow importing from backend without installing the package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_fake_communicate_class(delay: float = 0.0, raise_exc=None):
    """Return a fake edge_tts.Communicate class."""

    class FakeCommunicate:
        def __init__(self, text, voice, **kwargs):
            pass

        async def stream(self):
            if delay > 0:
                await asyncio.sleep(delay)
            if raise_exc:
                raise raise_exc
            # Yield nothing (empty stream)
            return
            yield  # make it an async generator

    return FakeCommunicate


# ---------------------------------------------------------------------------
# 1. Timeout triggers retry and eventual fallback / TTSError
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_timeout_triggers_retry():
    """
    edge-tts sleeps longer than the timeout; synthesize should retry once
    and then fall back to pyttsx3 (or raise TTSError), all within ~12s total.
    We mock pyttsx3 to also fail so we can confirm TTSError is raised.
    """
    import importlib
    from unittest.mock import patch, MagicMock

    # Provide a slow communicate that never finishes
    SlowCommunicate = _make_fake_communicate_class(delay=10.0)

    with patch('tts_engine.EDGE_TTS_AVAILABLE', True), \
         patch('tts_engine.edge_tts') as mock_edge, \
         patch('tts_engine.PYTTSX3_AVAILABLE', False):

        mock_edge.Communicate = SlowCommunicate

        import tts_engine
        importlib.reload(tts_engine)
        tts_engine.EDGE_TTS_AVAILABLE = True
        tts_engine.edge_tts = mock_edge
        tts_engine.PYTTSX3_AVAILABLE = False

        start = asyncio.get_event_loop().time()
        with pytest.raises(tts_engine.TTSError):
            await tts_engine.synthesize("Hello", timeout=0.5)
        elapsed = asyncio.get_event_loop().time() - start

        # Should have given up well under 6 seconds (2 * timeout + overhead)
        assert elapsed < 6.0, f"synthesize took too long: {elapsed:.2f}s"


# ---------------------------------------------------------------------------
# 2. pyttsx3 fallback when edge-tts always raises
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_pyttsx3_fallback():
    """
    edge-tts always raises; pyttsx3 returns valid bytes.
    synthesize should return those bytes with engine name 'pyttsx3'.
    """
    import importlib
    from unittest.mock import patch, MagicMock, AsyncMock

    FailCommunicate = _make_fake_communicate_class(raise_exc=RuntimeError("network error"))

    fake_wav = b"RIFF" + b"\x00" * 36  # minimal WAV header stub

    with patch('tts_engine.EDGE_TTS_AVAILABLE', True), \
         patch('tts_engine.edge_tts') as mock_edge, \
         patch('tts_engine.PYTTSX3_AVAILABLE', True), \
         patch('tts_engine.synthesize_pyttsx3', new_callable=AsyncMock, return_value=fake_wav):

        mock_edge.Communicate = FailCommunicate

        import tts_engine
        importlib.reload(tts_engine)
        tts_engine.EDGE_TTS_AVAILABLE = True
        tts_engine.edge_tts = mock_edge
        tts_engine.PYTTSX3_AVAILABLE = True

        # Patch directly on the module after reload
        with patch.object(tts_engine, 'synthesize_pyttsx3', new_callable=AsyncMock, return_value=fake_wav):
            audio, engine = await tts_engine.synthesize("Hello", timeout=0.5)

        assert audio == fake_wav
        assert engine == "pyttsx3"


# ---------------------------------------------------------------------------
# 3. All engines fail → TTSError
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_all_engines_fail():
    """
    Both edge-tts and pyttsx3 fail; synthesize must raise TTSError.
    """
    import importlib
    from unittest.mock import patch, MagicMock, AsyncMock

    FailCommunicate = _make_fake_communicate_class(raise_exc=RuntimeError("fail"))

    with patch('tts_engine.EDGE_TTS_AVAILABLE', True), \
         patch('tts_engine.edge_tts') as mock_edge, \
         patch('tts_engine.PYTTSX3_AVAILABLE', True):

        mock_edge.Communicate = FailCommunicate

        import tts_engine
        importlib.reload(tts_engine)
        tts_engine.EDGE_TTS_AVAILABLE = True
        tts_engine.edge_tts = mock_edge
        tts_engine.PYTTSX3_AVAILABLE = True

        async def failing_pyttsx3(text):
            raise tts_engine.TTSError("pyttsx3 also failed")

        with patch.object(tts_engine, 'synthesize_pyttsx3', side_effect=failing_pyttsx3):
            with pytest.raises(tts_engine.TTSError):
                await tts_engine.synthesize("Hello", timeout=0.5)
