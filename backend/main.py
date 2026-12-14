"""
main.py - FastAPI application for Voicy Type-to-Speak.

Pipeline:
  Browser → WebSocket /ws → chunker → TTS engine → audio output → virtual mic
"""

import asyncio
import json
import logging
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

import audio_output
import chunker
import latency_tracker
import translator
from tts_engine import VOICES, TTSError, synthesize

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO)

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
CONFIG_DIR = BASE_DIR / "config"
QUICK_PHRASES_FILE = CONFIG_DIR / "quick_phrases.json"

# ---------------------------------------------------------------------------
# Global mutable state (single-process, single-user MVP)
# ---------------------------------------------------------------------------

current_stop_event: asyncio.Event = asyncio.Event()
current_task: asyncio.Task | None = None
virtual_device_index: int | None = None
virtual_device_name: str = "default speakers"
active_tts_engine: str = "edge-tts"
quick_phrases: list[str] = []
BROWSER_TTS_MODE: bool = False  # set during lifespan startup


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    global virtual_device_index, virtual_device_name, quick_phrases, BROWSER_TTS_MODE

    # Init DB
    await latency_tracker.init_db()
    logger.info("Latency DB initialised.")

    # Detect virtual microphone
    virtual_device_index, virtual_device_name = audio_output.detect_virtual_device()
    logger.info("Audio device: %s (index=%s)", virtual_device_name, virtual_device_index)

    # Determine operating mode
    BROWSER_TTS_MODE = not audio_output.has_virtual_mic()
    if BROWSER_TTS_MODE:
        logger.info("No virtual mic found — running in browser TTS mode.")
    else:
        logger.info("Virtual mic found — running in server TTS mode.")

    # Load quick phrases
    if QUICK_PHRASES_FILE.exists():
        with open(QUICK_PHRASES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            quick_phrases = data.get("phrases", [])
    logger.info("Quick phrases loaded: %d", len(quick_phrases))

    yield


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Voicy — Type-to-Speak",
    description="""
## Type a message. Hear it in your meeting.

Voicy lets you type a message in your browser and have it spoken aloud in a live
Google Meet or Microsoft Teams call in near real time.

### Pipeline
```
Browser → WebSocket /ws → Translator → Chunker → TTS Engine → Audio Output → Virtual Mic / Browser Speech
```

### Key features
- **Streaming TTS** — speech starts on the first clause, not the full message
- **Multilingual translation** — 10 languages via Google Translate (no API key)
- **Dual-mode audio** — VB-Cable/BlackHole when available; browser `speechSynthesis` fallback
- **Quick phrases** — 6 configurable one-click phrases with keyboard shortcuts
- **Latency logging** — SQLite-backed, displayed live in the UI

### WebSocket protocol (`ws://localhost:8000/ws`)

**Client → Server:**
```json
{"text": "Hello world", "voice": "en-US-GuyNeural", "rate": "+0%", "pitch": "+0Hz", "target_lang": "es"}
```

**Server → Client message types:**
| type | payload | meaning |
|---|---|---|
| `speak` | `{"text": "chunk"}` | Browser TTS mode: speak this chunk |
| `speaking` | `{"status": "start"\|"done"}` | Speech started / finished |
| `translated` | `{"original": "...", "translated": "...", "detected": "en", "target": "es"}` | Translation preview with auto-detected source |
| `latency` | `{"ms": 342.1}` | Time from Enter to first audio |
| `error` | `{"message": "..."}` | TTS or server error |

**Client → Server (latency report, browser TTS mode only):**
```json
{"type": "latency_report", "ms": 312.5}
```
""",
    version="1.2.0",
    contact={
        "name": "Abhishek Kumar",
        "email": "abhishekkumarnwd71@gmail.com",
        "url": "https://github.com/abhish12345/Voicy",
    },
    license_info={
        "name": "MIT",
        "url": "https://github.com/abhish12345/Voicy/blob/main/LICENSE",
    },
    openapi_tags=[
        {"name": "status", "description": "Server health and configuration"},
        {"name": "speech", "description": "Stop speech and latency data"},
        {"name": "config", "description": "Quick phrases and supported languages"},
    ],
    lifespan=lifespan,
)

# Serve frontend static files
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")


# ---------------------------------------------------------------------------
# REST endpoints
# ---------------------------------------------------------------------------

@app.get("/")
async def serve_index():
    index_path = FRONTEND_DIR / "index.html"
    if index_path.exists():
        return FileResponse(str(index_path))
    return JSONResponse({"error": "Frontend not found."}, status_code=404)


@app.get("/api/status", tags=["status"])
async def api_status():
    return {
        "status": "ok",
        "tts_engine": active_tts_engine,
        "audio_device": virtual_device_name,
        "voices": VOICES,
        "browser_tts_mode": BROWSER_TTS_MODE,
    }


@app.get("/api/latency", tags=["speech"])
async def api_latency():
    rows = await latency_tracker.get_last_n(20)
    return {"measurements": rows}


@app.post("/api/stop", tags=["speech"])
async def api_stop():
    global current_stop_event, current_task
    current_stop_event.set()
    await audio_output.stop_playback()
    if current_task and not current_task.done():
        current_task.cancel()
    return {"stopped": True}


@app.get("/api/phrases", tags=["config"])
async def api_phrases():
    return {"phrases": quick_phrases}


@app.get("/api/languages", tags=["config"])
async def api_languages():
    return {"languages": translator.get_supported_languages()}


# ---------------------------------------------------------------------------
# WebSocket endpoint
# ---------------------------------------------------------------------------

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    global current_stop_event, current_task, active_tts_engine

    await websocket.accept()
    session_id = str(uuid.uuid4())
    logger.info("WebSocket connected: session=%s", session_id)

    # Tracks when the most recent text message arrived; used by latency_report handler.
    session_ws_received_at: float = time.monotonic()

    try:
        while True:
            raw = await websocket.receive_text()

            # --- Parse incoming message ---
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                await websocket.send_text(
                    json.dumps({"type": "error", "message": "Invalid JSON."})
                )
                continue

            msg_type = payload.get("type", "")

            # Handle latency reports from browser TTS mode
            if msg_type == "latency_report":
                ms = payload.get("ms")
                if isinstance(ms, (int, float)) and ms > 0:
                    t = session_ws_received_at if session_ws_received_at else time.monotonic()
                    await latency_tracker.record(session_id, t, t + ms / 1000, "browser-tts")
                continue

            text = payload.get("text", "").strip()
            voice = payload.get("voice", "en-US-GuyNeural")
            rate = payload.get("rate", "+0%")
            pitch = payload.get("pitch", "+0Hz")
            target_lang = payload.get("target_lang", "en")

            if not text:
                continue

            # --- Cancel any currently playing speech ---
            current_stop_event.set()
            if current_task and not current_task.done():
                current_task.cancel()
                try:
                    await asyncio.wait_for(asyncio.shield(current_task), timeout=0.3)
                except (asyncio.TimeoutError, asyncio.CancelledError):
                    pass
            await audio_output.stop_playback()

            # Fresh stop event for this utterance
            current_stop_event = asyncio.Event()
            stop_event = current_stop_event

            ws_received_at = time.monotonic()
            session_ws_received_at = ws_received_at

            # Translate text if target language differs from detected source
            original_text = text
            await websocket.send_text(
                json.dumps({"type": "stage", "stage": "translating"})
            )
            translated_text, detected_lang = await translator.translate(text, target_lang)
            if translated_text != original_text:
                await websocket.send_text(
                    json.dumps({
                        "type": "translated",
                        "original": original_text,
                        "translated": translated_text,
                        "detected": detected_lang,
                        "target": target_lang,
                    })
                )
            text = translated_text

            # Split into speakable chunks
            chunks = chunker.chunk_text(text)
            if not chunks:
                continue

            await websocket.send_text(
                json.dumps({"type": "stage", "stage": "synthesizing"})
            )
            await websocket.send_text(
                json.dumps({"type": "speaking", "status": "start"})
            )

            # Mutable containers so the nested coroutine can write state back.
            state: dict = {"first_audio_at": None, "engine_used": "edge-tts"}

            if BROWSER_TTS_MODE:
                # Browser TTS mode: send text chunks to the client instead of
                # synthesizing audio server-side.
                async def speak_all_chunks():
                    for chunk in chunks:
                        if stop_event.is_set():
                            break
                        await websocket.send_text(
                            json.dumps({"type": "speak", "text": chunk})
                        )
                    await websocket.send_text(
                        json.dumps({"type": "speaking", "status": "done"})
                    )
            else:
                async def speak_all_chunks():
                    for chunk in chunks:
                        if stop_event.is_set():
                            break

                        try:
                            audio_bytes, engine_name = await synthesize(
                                chunk, voice=voice, rate=rate, pitch=pitch
                            )
                            state["engine_used"] = engine_name
                        except TTSError as exc:
                            await websocket.send_text(
                                json.dumps({"type": "error", "message": str(exc)})
                            )
                            return

                        if stop_event.is_set():
                            break

                        if state["first_audio_at"] is None:
                            state["first_audio_at"] = time.monotonic()
                            latency_ms = (state["first_audio_at"] - ws_received_at) * 1000
                            await websocket.send_text(
                                json.dumps({"type": "stage", "stage": "speaking"})
                            )
                            await websocket.send_text(
                                json.dumps({"type": "latency", "ms": round(latency_ms, 1)})
                            )

                        await audio_output.play_audio_bytes(
                            audio_bytes, virtual_device_index, stop_event
                        )

                    await websocket.send_text(
                        json.dumps({"type": "speaking", "status": "done"})
                    )

                    if state["first_audio_at"] is not None:
                        await latency_tracker.record(
                            session_id, ws_received_at, state["first_audio_at"], state["engine_used"]
                        )

            current_task = asyncio.create_task(speak_all_chunks())
            try:
                await current_task
            except asyncio.CancelledError:
                await websocket.send_text(
                    json.dumps({"type": "speaking", "status": "done"})
                )

            # Update global engine tracker after the task finishes
            active_tts_engine = state["engine_used"]

    except WebSocketDisconnect:
        logger.info("WebSocket disconnected: session=%s", session_id)
        current_stop_event.set()
        if current_task and not current_task.done():
            current_task.cancel()
        await audio_output.stop_playback()
    except Exception as exc:
        logger.error("WebSocket error: %s", exc)
        try:
            await websocket.send_text(
                json.dumps({"type": "error", "message": "Internal server error."})
            )
        except Exception:
            pass
