"""
test_browser_tts_mode.py - Tests for browser TTS mode (no virtual mic).

When has_virtual_mic() returns False the server must:
  - report browser_tts_mode: true in /api/status
  - send {"type":"speak","text":"..."} messages over WebSocket instead of
    running edge-tts / playing audio
"""

import sys
import os
import json
import importlib

import pytest
from unittest.mock import patch, AsyncMock, MagicMock

# Allow importing from backend without installing the package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))


# ---------------------------------------------------------------------------
# Shared fixtures / helpers
# ---------------------------------------------------------------------------

def _build_app(has_virtual_mic_retval: bool):
    """
    Reload main with BROWSER_TTS_MODE forced to (not has_virtual_mic_retval).
    Returns the reloaded main module.
    """
    with patch('audio_output.detect_virtual_device', return_value=(None, 'default speakers')), \
         patch('audio_output.has_virtual_mic', return_value=has_virtual_mic_retval), \
         patch('latency_tracker.init_db', new_callable=AsyncMock), \
         patch('latency_tracker.record', new_callable=AsyncMock), \
         patch.dict('sys.modules', {
             'sounddevice': MagicMock(),
             'pydub': MagicMock(),
             'numpy': MagicMock(),
         }):
        import main as main_module
        importlib.reload(main_module)
        # Force the module-level flag to reflect the patched has_virtual_mic
        main_module.BROWSER_TTS_MODE = not has_virtual_mic_retval
        return main_module


# ---------------------------------------------------------------------------
# 1. WebSocket sends {"type":"speak"} chunks, no "audio" messages
# ---------------------------------------------------------------------------

def test_browser_tts_mode_ws_sends_speak_chunks():
    """
    With has_virtual_mic() == False (BROWSER_TTS_MODE = True), connecting
    via WebSocket and sending a text message must yield at least one
    {"type": "speak", "text": "..."} message and must NOT yield any
    {"type": "audio"} message.  synthesize must not be called.
    """
    with patch('audio_output.detect_virtual_device', return_value=(None, 'default speakers')), \
         patch('audio_output.has_virtual_mic', return_value=False), \
         patch('latency_tracker.init_db', new_callable=AsyncMock), \
         patch('latency_tracker.record', new_callable=AsyncMock), \
         patch.dict('sys.modules', {
             'sounddevice': MagicMock(),
             'pydub': MagicMock(),
             'numpy': MagicMock(),
         }):
        import main as main_module
        importlib.reload(main_module)
        main_module.BROWSER_TTS_MODE = True  # no virtual mic → browser mode

        with patch('main.synthesize') as mock_synth, \
             patch.object(main_module.audio_output, 'stop_playback', new_callable=AsyncMock):

            from starlette.testclient import TestClient

            received = []
            with TestClient(main_module.app) as client:
                with client.websocket_connect('/ws') as ws:
                    ws.send_json({
                        'text': 'Hello, world.',
                        'voice': 'en-US-GuyNeural',
                        'rate': '+0%',
                        'pitch': '+0Hz',
                    })
                    for _ in range(20):
                        try:
                            msg = ws.receive_json()
                            received.append(msg)
                            if msg.get('type') == 'speaking' and msg.get('status') == 'done':
                                break
                        except Exception:
                            break

        # At least one speak chunk was sent
        speak_msgs = [m for m in received if m.get('type') == 'speak']
        assert len(speak_msgs) >= 1, f'Expected speak messages, got: {received}'

        # Every speak message has a non-empty text field
        for m in speak_msgs:
            assert m.get('text'), f'speak message has empty text: {m}'

        # No audio messages
        audio_msgs = [m for m in received if m.get('type') == 'audio']
        assert len(audio_msgs) == 0, f'Unexpected audio messages in browser TTS mode: {audio_msgs}'

        # synthesize was never called
        mock_synth.assert_not_called()


# ---------------------------------------------------------------------------
# 2. /api/status reports browser_tts_mode: true
# ---------------------------------------------------------------------------

def test_browser_tts_mode_status_endpoint():
    """
    With has_virtual_mic() == False, GET /api/status must include
    "browser_tts_mode": true.
    """
    with patch('audio_output.detect_virtual_device', return_value=(None, 'default speakers')), \
         patch('audio_output.has_virtual_mic', return_value=False), \
         patch('latency_tracker.init_db', new_callable=AsyncMock), \
         patch('latency_tracker.record', new_callable=AsyncMock), \
         patch.dict('sys.modules', {
             'sounddevice': MagicMock(),
             'pydub': MagicMock(),
             'numpy': MagicMock(),
         }):
        import main as main_module
        importlib.reload(main_module)
        main_module.BROWSER_TTS_MODE = True

        with patch.object(main_module.audio_output, 'stop_playback', new_callable=AsyncMock):
            from starlette.testclient import TestClient

            with TestClient(main_module.app) as client:
                response = client.get('/api/status')

    assert response.status_code == 200
    data = response.json()
    assert data.get('browser_tts_mode') is True, \
        f'Expected browser_tts_mode=true, got: {data}'


# ---------------------------------------------------------------------------
# 3. Multi-sentence text produces multiple speak messages (chunking works)
# ---------------------------------------------------------------------------

def test_browser_tts_mode_chunking():
    """
    With BROWSER_TTS_MODE = True, sending "Hello, world. How are you?" must
    produce more than one {"type": "speak"} message (the chunker splits it).
    """
    with patch('audio_output.detect_virtual_device', return_value=(None, 'default speakers')), \
         patch('audio_output.has_virtual_mic', return_value=False), \
         patch('latency_tracker.init_db', new_callable=AsyncMock), \
         patch('latency_tracker.record', new_callable=AsyncMock), \
         patch.dict('sys.modules', {
             'sounddevice': MagicMock(),
             'pydub': MagicMock(),
             'numpy': MagicMock(),
         }):
        import main as main_module
        importlib.reload(main_module)
        main_module.BROWSER_TTS_MODE = True

        with patch.object(main_module.audio_output, 'stop_playback', new_callable=AsyncMock):
            from starlette.testclient import TestClient

            received = []
            with TestClient(main_module.app) as client:
                with client.websocket_connect('/ws') as ws:
                    ws.send_json({
                        'text': 'Hello, world. How are you?',
                        'voice': 'en-US-GuyNeural',
                        'rate': '+0%',
                        'pitch': '+0Hz',
                    })
                    for _ in range(20):
                        try:
                            msg = ws.receive_json()
                            received.append(msg)
                            if msg.get('type') == 'speaking' and msg.get('status') == 'done':
                                break
                        except Exception:
                            break

    speak_msgs = [m for m in received if m.get('type') == 'speak']
    assert len(speak_msgs) > 1, \
        f'Expected multiple speak chunks for multi-sentence text, got {len(speak_msgs)}: {speak_msgs}'
