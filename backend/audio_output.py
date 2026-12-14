"""
audio_output.py - Platform-aware virtual microphone detection and audio playback.

Detects virtual audio devices (VB-Cable on Windows, BlackHole on Mac,
PulseAudio virtual sink on Linux) and plays MP3 audio bytes through them
so the speech goes into Meet/Teams as microphone input.
"""

import asyncio
import io
import logging
import platform
import sys
from typing import Tuple, Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Optional imports — degrade gracefully if not installed.
# ---------------------------------------------------------------------------
try:
    import sounddevice as sd
    SOUNDDEVICE_AVAILABLE = True
except ImportError:
    logger.warning("sounddevice not installed — audio playback disabled.")
    sd = None  # type: ignore
    SOUNDDEVICE_AVAILABLE = False

try:
    import numpy as np
    NUMPY_AVAILABLE = True
except ImportError:
    logger.warning("numpy not installed — audio playback disabled.")
    np = None  # type: ignore
    NUMPY_AVAILABLE = False

try:
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except ImportError:
    logger.warning("pydub not installed — audio decoding disabled.")
    AudioSegment = None  # type: ignore
    PYDUB_AVAILABLE = False


# ---------------------------------------------------------------------------
# Virtual device detection
# ---------------------------------------------------------------------------

def detect_virtual_device() -> Tuple[Optional[int], str]:
    """
    Find a virtual audio device suitable for routing TTS to a video call.

    Windows: looks for 'CABLE', 'VB-Audio', or 'VB-Cable' in device name.
    Mac:     looks for 'BlackHole'.
    Linux:   looks for 'pulse' or 'virtual'.

    Returns (device_index, device_name) or (None, 'default speakers').
    Never raises.
    """
    if not SOUNDDEVICE_AVAILABLE:
        return None, "default speakers (sounddevice unavailable)"

    try:
        os_name = platform.system()
        if os_name == "Windows":
            keywords = ["cable", "vb-audio", "vb-cable"]
        elif os_name == "Darwin":
            keywords = ["blackhole"]
        else:  # Linux and others
            keywords = ["pulse", "virtual"]

        devices = sd.query_devices()
        for idx, dev in enumerate(devices):
            name_lower = dev["name"].lower()
            if any(kw in name_lower for kw in keywords):
                # Prefer output devices (max_output_channels > 0)
                if dev.get("max_output_channels", 0) > 0:
                    logger.info("Found virtual device at index %d: %s", idx, dev["name"])
                    return idx, dev["name"]

        # Second pass — accept input-only virtual devices too
        for idx, dev in enumerate(devices):
            name_lower = dev["name"].lower()
            if any(kw in name_lower for kw in keywords):
                logger.info("Found virtual device (input-only) at index %d: %s", idx, dev["name"])
                return idx, dev["name"]

    except Exception as exc:  # noqa: BLE001
        logger.warning("detect_virtual_device failed: %s", exc)

    return None, "default speakers"


# ---------------------------------------------------------------------------
# Playback
# ---------------------------------------------------------------------------

async def play_audio_bytes(
    audio_bytes: bytes,
    device_index: Optional[int],
    stop_event: asyncio.Event,
) -> None:
    """
    Decode MP3 audio_bytes and play through device_index (or default if None).

    Checks stop_event before and after play; calls sounddevice.stop() if set.
    Blocking sounddevice calls run in a thread executor to avoid blocking the
    event loop.
    """
    if stop_event.is_set():
        return

    if not SOUNDDEVICE_AVAILABLE or not NUMPY_AVAILABLE:
        logger.warning("Audio playback skipped — sounddevice/numpy not available.")
        return

    if not PYDUB_AVAILABLE or AudioSegment is None:
        logger.warning("Audio playback skipped — pydub not available (install ffmpeg).")
        return

    loop = asyncio.get_event_loop()

    def _decode_and_play() -> None:
        try:
            audio_fmt = "wav" if audio_bytes[:4] == b"RIFF" else "mp3"
            seg = AudioSegment.from_file(io.BytesIO(audio_bytes), format=audio_fmt)
            samples = np.array(seg.get_array_of_samples(), dtype=np.float32)
            # Normalize to [-1, 1]
            max_val = float(2 ** (seg.sample_width * 8 - 1))
            samples /= max_val
            # Reshape for stereo
            if seg.channels == 2:
                samples = samples.reshape(-1, 2)

            if stop_event.is_set():
                return

            kwargs = {
                "samplerate": seg.frame_rate,
                "channels": seg.channels,
                "blocking": True,
            }
            if device_index is not None:
                kwargs["device"] = device_index

            sd.play(samples, **kwargs)

            if stop_event.is_set():
                sd.stop()
        except Exception as exc:  # noqa: BLE001
            logger.error("play_audio_bytes error: %s", exc)

    await loop.run_in_executor(None, _decode_and_play)


async def stop_playback() -> None:
    """Stop any ongoing sounddevice playback."""
    if not SOUNDDEVICE_AVAILABLE:
        return
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, sd.stop)


# ---------------------------------------------------------------------------
# Virtual mic presence check
# ---------------------------------------------------------------------------

def has_virtual_mic() -> bool:
    """
    Return True if a virtual audio device (VB-Cable, BlackHole, PulseAudio
    virtual sink) is found on the current system; False otherwise.

    Reuses detect_virtual_device() — a non-None device index means a virtual
    mic is present.
    """
    device_index, _ = detect_virtual_device()
    return device_index is not None
