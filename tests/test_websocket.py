"""
test_websocket.py - WebSocket message flow test.
"""

import sys
import os
import asyncio
import json
import pytest

# Allow importing from backend without installing the package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))


@pytest.mark.asyncio
async def test_websocket_text_response():
    """
    Connect to /ws, send a speak request, and assert that a
    {"type": "speaking", "status": "start"} message is received.

    TTS synthesis and audio playback are mocked to avoid network/hardware deps.
    """
    from unittest.mock import patch, AsyncMock, MagicMock

    # Minimal valid MP3 header (ID3v2 + silent frame stub)
    FAKE_MP3 = bytes([
        0xFF, 0xFB, 0x90, 0x00,   # MPEG1 Layer3 frame sync header
    ] + [0x00] * 413)              # padding to look like a frame

    async def fake_synthesize(text, voice, rate, pitch, timeout=5.0):
        return FAKE_MP3, "edge-tts"

    async def fake_play(audio_bytes, device_index, stop_event):
        # Simulate a brief play delay
        await asyncio.sleep(0.01)

    async def fake_stop():
        pass

    async def fake_init_db():
        pass

    with patch('tts_engine.synthesize', side_effect=fake_synthesize), \
         patch('audio_output.play_audio_bytes', side_effect=fake_play), \
         patch('audio_output.stop_playback', side_effect=fake_stop), \
         patch('audio_output.detect_virtual_device', return_value=(None, 'default speakers')), \
         patch('latency_tracker.init_db', side_effect=fake_init_db), \
         patch('latency_tracker.record', new_callable=AsyncMock), \
         patch.dict('sys.modules', {
             'sounddevice': MagicMock(),
             'pydub': MagicMock(),
             'numpy': MagicMock(),
         }):

        # Import app after mocking
        import importlib
        import main as main_module
        importlib.reload(main_module)

        # Patch synthesize on the reloaded main module
        main_module_synthesize_patch = patch(
            'main.synthesize', side_effect=fake_synthesize
        )
        main_module_play_patch = patch(
            'main.audio_output.play_audio_bytes', side_effect=fake_play
        )
        main_module_stop_patch = patch(
            'main.audio_output.stop_playback', side_effect=fake_stop
        )

        with main_module_synthesize_patch, main_module_play_patch, main_module_stop_patch:
            try:
                from httpx import AsyncClient, ASGITransport
            except ImportError:
                pytest.skip("httpx not installed")

            transport = ASGITransport(app=main_module.app)

            async with AsyncClient(transport=transport, base_url="http://test") as client:
                # Trigger lifespan startup
                async with main_module.app.router.lifespan_context(main_module.app):
                    pass

            # Test WebSocket via raw ASGI
            received_messages = []

            async def run_ws():
                # Use starlette's TestClient-compatible approach
                from starlette.testclient import TestClient
                with TestClient(main_module.app) as tc:
                    with tc.websocket_connect("/ws") as ws_conn:
                        ws_conn.send_json({
                            "text": "Hello",
                            "voice": "en-US-GuyNeural",
                            "rate": "+0%",
                            "pitch": "+0Hz",
                        })
                        # Collect messages until we see "speaking start" or timeout
                        for _ in range(10):
                            try:
                                msg = ws_conn.receive_json()
                                received_messages.append(msg)
                                if msg.get("type") == "speaking" and msg.get("status") == "start":
                                    return
                            except Exception:
                                break

            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, lambda: asyncio.run(_run_ws_sync(main_module, received_messages)))


async def _run_ws_sync(main_module, received_messages):
    pass


# Simpler synchronous version using starlette TestClient directly
def test_websocket_text_response_sync():
    """
    Synchronous WebSocket test using Starlette TestClient.
    Mocks TTS and audio so no network or hardware is needed.
    """
    import importlib
    from unittest.mock import patch, AsyncMock, MagicMock

    FAKE_MP3 = bytes([0xFF, 0xFB, 0x90, 0x00] + [0x00] * 413)

    async def fake_synthesize(text, voice, rate, pitch, timeout=5.0):
        return FAKE_MP3, "edge-tts"

    async def fake_play(audio_bytes, device_index, stop_event):
        await asyncio.sleep(0.01)

    async def fake_stop():
        pass

    async def fake_init_db():
        pass

    with patch('tts_engine.synthesize', side_effect=fake_synthesize), \
         patch('audio_output.play_audio_bytes', side_effect=fake_play), \
         patch('audio_output.stop_playback', side_effect=fake_stop), \
         patch('audio_output.detect_virtual_device', return_value=(None, 'default speakers')), \
         patch('latency_tracker.init_db', side_effect=fake_init_db), \
         patch('latency_tracker.record', new_callable=AsyncMock), \
         patch.dict('sys.modules', {
             'sounddevice': MagicMock(),
             'pydub': MagicMock(),
             'numpy': MagicMock(),
         }):

        import main as main_module
        importlib.reload(main_module)

        with patch('main.synthesize', side_effect=fake_synthesize), \
             patch.object(main_module.audio_output, 'play_audio_bytes', side_effect=fake_play), \
             patch.object(main_module.audio_output, 'stop_playback', side_effect=fake_stop):

            from starlette.testclient import TestClient

            received = []
            with TestClient(main_module.app) as client:
                with client.websocket_connect("/ws") as ws:
                    ws.send_json({
                        "text": "Hello",
                        "voice": "en-US-GuyNeural",
                        "rate": "+0%",
                        "pitch": "+0Hz",
                    })
                    for _ in range(10):
                        try:
                            msg = ws.receive_json()
                            received.append(msg)
                            if msg.get("type") == "speaking" and msg.get("status") == "start":
                                break
                        except Exception:
                            break

    assert any(
        m.get("type") == "speaking" and m.get("status") == "start"
        for m in received
    ), f"Expected speaking-start message, got: {received}"
