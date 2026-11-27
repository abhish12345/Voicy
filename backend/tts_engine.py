"""
tts_engine.py - TTS synthesis with edge-tts primary and pyttsx3 fallback.

edge-tts is free, streams audio, and produces natural-sounding speech but
requires an internet connection. pyttsx3 is offline but lower quality.
"""

import asyncio
import io
import logging
import os
import tempfile
from typing import Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional imports
# ---------------------------------------------------------------------------
try:
    import edge_tts
    EDGE_TTS_AVAILABLE = True
except ImportError:
    logger.warning("edge-tts not installed — will use pyttsx3 only.")
    edge_tts = None  # type: ignore
    EDGE_TTS_AVAILABLE = False

try:
    import pyttsx3 as _pyttsx3_module
    PYTTSX3_AVAILABLE = True
except ImportError:
    logger.warning("pyttsx3 not installed — offline TTS unavailable.")
    _pyttsx3_module = None  # type: ignore
    PYTTSX3_AVAILABLE = False


# ---------------------------------------------------------------------------
# Public voice catalogue
# ---------------------------------------------------------------------------

VOICES = {
    "en-US-GuyNeural": "Guy (US)",
    "en-US-JennyNeural": "Jenny (US)",
    "en-GB-RyanNeural": "Ryan (GB)",
}


# ---------------------------------------------------------------------------
# Error type
# ---------------------------------------------------------------------------

class TTSError(Exception):
    """Raised when all TTS engines fail to produce audio."""


# ---------------------------------------------------------------------------
# Engine implementations
# ---------------------------------------------------------------------------

async def synthesize_edge_tts(
    text: str,
    voice: str,
    rate: str = "+0%",
    pitch: str = "+0Hz",
) -> bytes:
    """
    Synthesize text using edge-tts and return raw MP3 bytes.

    Raises TTSError on any failure.
    """
    if not EDGE_TTS_AVAILABLE or edge_tts is None:
        raise TTSError("edge-tts is not installed.")

    try:
        communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
        audio_chunks = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_chunks.append(chunk["data"])
        if not audio_chunks:
            raise TTSError("edge-tts returned no audio data.")
        return b"".join(audio_chunks)
    except TTSError:
        raise
    except Exception as exc:
        raise TTSError(f"edge-tts synthesis failed: {exc}") from exc


async def synthesize_pyttsx3(text: str) -> bytes:
    """
    Synthesize text using pyttsx3 (offline) and return WAV bytes.

    Runs the blocking pyttsx3 calls in a thread executor.
    Raises TTSError on failure.
    """
    if not PYTTSX3_AVAILABLE or _pyttsx3_module is None:
        raise TTSError("pyttsx3 is not installed.")

    loop = asyncio.get_event_loop()

    def _run_pyttsx3() -> bytes:
        engine = _pyttsx3_module.init()
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                tmp_path = tmp.name

            engine.save_to_file(text, tmp_path)
            engine.runAndWait()

            with open(tmp_path, "rb") as f:
                data = f.read()
            return data
        finally:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            try:
                engine.stop()
            except Exception:  # noqa: BLE001
                pass

    try:
        return await loop.run_in_executor(None, _run_pyttsx3)
    except TTSError:
        raise
    except Exception as exc:
        raise TTSError(f"pyttsx3 synthesis failed: {exc}") from exc


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

async def synthesize(
    text: str,
    voice: str = "en-US-GuyNeural",
    rate: str = "+0%",
    pitch: str = "+0Hz",
    timeout: float = 5.0,
) -> Tuple[bytes, str]:
    """
    Synthesize text to audio bytes, trying edge-tts first with fallback.

    Strategy:
      1. Try edge-tts with asyncio.wait_for(timeout).
      2. On timeout or exception, retry once.
      3. If second attempt also fails, try pyttsx3.
      4. If pyttsx3 also fails, raise TTSError.

    Returns (audio_bytes, engine_name) where engine_name is "edge-tts" or "pyttsx3".
    """
    if not text or not text.strip():
        raise TTSError("Cannot synthesize empty text.")

    # --- Attempt 1: edge-tts ---
    if EDGE_TTS_AVAILABLE:
        try:
            audio = await asyncio.wait_for(
                synthesize_edge_tts(text, voice, rate, pitch),
                timeout=timeout,
            )
            return audio, "edge-tts"
        except (asyncio.TimeoutError, TTSError, Exception) as exc:
            logger.warning("edge-tts attempt 1 failed: %s — retrying.", exc)

        # --- Attempt 2: edge-tts retry ---
        try:
            audio = await asyncio.wait_for(
                synthesize_edge_tts(text, voice, rate, pitch),
                timeout=timeout,
            )
            return audio, "edge-tts"
        except (asyncio.TimeoutError, TTSError, Exception) as exc:
            logger.warning("edge-tts attempt 2 failed: %s — falling back to pyttsx3.", exc)

    # --- Attempt 3: pyttsx3 fallback ---
    if PYTTSX3_AVAILABLE:
        try:
            audio = await synthesize_pyttsx3(text)
            return audio, "pyttsx3"
        except TTSError as exc:
            logger.error("pyttsx3 fallback failed: %s", exc)
            raise TTSError(
                "Speech synthesis failed: all TTS engines are unavailable. "
                "Check your internet connection (edge-tts) or pyttsx3 installation."
            ) from exc

    raise TTSError(
        "Speech synthesis failed: no TTS engine is available. "
        "Install edge-tts (requires internet) or pyttsx3 (offline)."
    )
