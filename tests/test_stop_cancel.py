"""
test_stop_cancel.py - Tests for stop/cancel behavior.
"""

import sys
import os
import asyncio
import pytest

# Allow importing from backend without installing the package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))


# ---------------------------------------------------------------------------
# 1. stop_event interrupts chunk iteration
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_stop_event_interrupts_chunks():
    """
    Simulate the per-chunk loop in the WebSocket handler.
    The stop_event is set after the first chunk is processed;
    the loop should not process the second chunk.
    """
    from unittest.mock import AsyncMock

    stop_event = asyncio.Event()
    chunks = ["Hello,", "world.", "How are you?"]
    processed = []

    # Fake synthesize: returns dummy bytes, sets stop_event after first call
    call_count = 0

    async def fake_synthesize(text, voice, rate, pitch):
        nonlocal call_count
        call_count += 1
        processed.append(text)
        if call_count == 1:
            stop_event.set()
        return b"fake-audio", "edge-tts"

    # Fake play: no-op
    async def fake_play(audio_bytes, device_index, se):
        pass

    for chunk in chunks:
        if stop_event.is_set():
            break
        audio, engine = await fake_synthesize(chunk, "en-US-GuyNeural", "+0%", "+0Hz")
        await fake_play(audio, None, stop_event)

    # Only the first chunk should have been processed before stop fired
    assert len(processed) == 1
    assert processed[0] == "Hello,"


# ---------------------------------------------------------------------------
# 2. POST /api/stop returns {"stopped": true}
# ---------------------------------------------------------------------------

def test_stop_endpoint():
    """
    Use FastAPI TestClient to POST /api/stop and verify the response.
    TTS and audio modules are not exercised in this test.
    """
    from unittest.mock import patch, MagicMock, AsyncMock
    from fastapi.testclient import TestClient

    # Patch heavy optional dependencies before importing main
    with patch.dict('sys.modules', {
        'sounddevice': MagicMock(),
        'pydub': MagicMock(),
        'edge_tts': MagicMock(),
        'pyttsx3': MagicMock(),
        'numpy': MagicMock(),
        'aiosqlite': MagicMock(),
    }):
        # Patch init_db so lifespan doesn't block
        with patch('latency_tracker.init_db', new_callable=AsyncMock):
            with patch('audio_output.detect_virtual_device', return_value=(None, 'default speakers')):
                with patch('audio_output.stop_playback', new_callable=AsyncMock):
                    # Import after patching
                    import importlib
                    import main as main_module
                    importlib.reload(main_module)

                    client = TestClient(main_module.app)
                    response = client.post('/api/stop')
                    assert response.status_code == 200
                    assert response.json() == {"stopped": True}
