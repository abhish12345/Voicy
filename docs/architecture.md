# Voicy — Architecture

## Pipeline diagram

```mermaid
flowchart LR
    Browser -->|WebSocket text| Chunker
    Chunker -->|chunks| TTSEngine
    TTSEngine -->|MP3 bytes| AudioOutput
    AudioOutput -->|PCM stream| VirtualMic
    VirtualMic -->|audio input| MeetTeams
    Browser -->|POST /api/stop| StopSignal
    StopSignal -->|asyncio.Event| TTSEngine
    StopSignal -->|sounddevice.stop| AudioOutput
    TTSEngine -->|latency event| LatencyTracker
    LatencyTracker -->|SQLite| DB[(voicy_latency.db)]
    Browser -->|GET /api/latency| DB
```

---

## Node descriptions

### Browser

A single-page HTML/JS application served at `GET /`. It:

- Maintains a WebSocket connection to `ws://localhost:8000/ws` with automatic reconnection.
- Sends `{"text": "...", "voice": "...", "rate": "...", "pitch": "..."}` on Enter.
- Renders a speaking indicator, error banners, quick-phrase buttons, and a latency table.
- Calls `POST /api/stop` and sends an empty WS message to cancel speech.

### Chunker (`backend/chunker.py`)

Splits the incoming text on sentence and clause boundaries (`.`, `!`, `?`, `;`, `,`) so TTS can start on the first chunk before the full message is synthesized. Chunks shorter than 3 characters are merged into the previous chunk to avoid orphaned punctuation. This is the primary latency-reduction mechanism: a 20-word message is audible within ~300–600 ms of pressing Enter.

### TTS Engine (`backend/tts_engine.py`)

Implements a two-tier synthesis strategy:

1. **edge-tts (primary)** — Microsoft Edge Neural TTS. Genuinely async (`async for chunk in communicate.stream()`). Wrapped with `asyncio.wait_for` and retried once on timeout or error.
2. **pyttsx3 (fallback)** — Offline local TTS. Runs in a thread executor via `loop.run_in_executor` to avoid blocking the event loop.

Returns `(audio_bytes, engine_name)`. Raises `TTSError` only when both engines fail.

### Audio Output (`backend/audio_output.py`)

Decodes MP3 bytes to PCM using pydub (`AudioSegment.from_file`), normalizes to float32 `[-1, 1]`, and plays via `sounddevice.play()`. All blocking calls run in a thread executor. The `stop_event` is checked before and after each `play()` call so cancellation is near-instant.

### Virtual Mic

A virtual audio cable device (VB-Cable on Windows, BlackHole on macOS, PulseAudio null sink on Linux) that presents a software loopback: audio played to its output appears as microphone input. The meeting app (Meet/Teams) selects this as its microphone source.

### Meet / Teams

Standard video conferencing app. Only configuration needed: set microphone to the virtual cable device. No plugin or extension required.

### Stop Signal

`POST /api/stop` sets an `asyncio.Event` and calls `sounddevice.stop()`. The per-chunk loop checks the event between chunks; `play_audio_bytes` checks it before and after `sounddevice.play()`. Speech stops within one chunk boundary (typically < 1 s).

### Latency Tracker (`backend/latency_tracker.py`)

Records two monotonic timestamps per utterance:

- `ws_received_at` — when the WebSocket message arrives.
- `first_audio_at` — when `sounddevice.play()` is called for the first chunk.

`latency_ms = (first_audio_at - ws_received_at) * 1000`

Stored in SQLite (`voicy_latency.db`). The browser fetches the last 20 rows from `GET /api/latency` every 10 seconds.

---

## Latency logging path

```
User presses Enter
  │
  ├─ ws_received_at = time.monotonic()          # recorded in /ws handler
  │
  ├─ chunk_text(text)                           # ~microseconds
  │
  ├─ synthesize(chunk[0], ...)                  # ~200–500 ms (edge-tts network)
  │
  ├─ first_audio_at = time.monotonic()          # recorded before play()
  │
  └─ latency_tracker.record(...)                # INSERT into SQLite
       latency_ms = (first_audio_at - ws_received_at) * 1000
```

Typical observed values: 300–700 ms on a good connection with edge-tts; 100–300 ms with pyttsx3 (offline, lower quality).
