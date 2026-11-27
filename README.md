# Voicy — Type-to-Speak Voice Tool

Type a message in your browser and have it spoken aloud in a live Google Meet or Microsoft Teams call in near real time.

---

## How to run

### Prerequisites

- Python 3.11+
- A virtual audio cable:
  - **Windows**: [VB-Cable](https://vb-audio.com/Cable/) (free)
  - **Mac**: [BlackHole](https://existential.audio/blackhole/)
  - **Linux**: PulseAudio virtual sink (`pactl load-module module-null-sink`)
- In your Meet/Teams call, set the microphone input to the virtual cable device.

### Start the server

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

Open [http://localhost:8000](http://localhost:8000) in your browser.

### Run the tests

```bash
# From the project root
PYTHONPATH=backend pytest tests/ -v
```

On Windows (PowerShell):

```powershell
$env:PYTHONPATH = "backend"
pytest tests/ -v
```

---

## Architecture

```
Browser
  │  (WebSocket text message)
  ▼
FastAPI /ws
  │
  ├─► Chunker          splits "Hello, world. How are you?" into
  │                    ["Hello,", "world.", "How are you?"]
  │
  ├─► TTS Engine       edge-tts (primary, streams MP3 over HTTPS)
  │                    pyttsx3  (fallback, offline WAV)
  │
  ├─► Audio Output     decodes MP3 → float32 PCM
  │                    sounddevice.play() → virtual mic device
  │
  └─► Virtual Mic ──► Meet / Teams (hears it as your microphone)

Browser ──(POST /api/stop)──► asyncio.Event ──► cancel chunks + sounddevice.stop()
Browser ──(GET /api/latency)──► SQLite voicy_latency.db
```

---

## Design decisions

### 1. edge-tts vs alternatives

**Choice**: `edge-tts` (wraps Microsoft Edge's online TTS, free tier).

| | edge-tts | Google TTS | pyttsx3 |
|---|---|---|---|
| Cost | Free | Pay-per-character | Free |
| Quality | High (Neural voices) | High | Low–Medium |
| Requires internet | Yes | Yes | No |
| Streams | Yes (async chunks) | No (full response) | No |

**Trade-off**: edge-tts delivers high-quality, natural-sounding speech at zero cost but requires an internet connection. If the network is unavailable, pyttsx3 covers the fallback with offline synthesis — lower quality but always available.

### 2. Chunking strategy

**Choice**: Split on sentence and clause boundaries (`.`, `!`, `?`, `;`, `,`).

Starting TTS on the very first clause (e.g. "Hello,") means audio starts playing within ~300–600 ms of pressing Enter rather than waiting for the full message to be synthesized.

**Trade-off**: Shorter chunks improve perceived latency but can produce slightly unnatural pauses at commas. Longer chunks sound more natural but delay first audio. The 3-character merge rule avoids orphaned punctuation like standalone "I".

### 3. WebSocket vs HTTP polling

**Choice**: WebSocket for the speak/stop pipeline; plain REST for status and latency.

WebSocket gives the server a push channel to signal `speaking:start`, `latency`, and `speaking:done` without the client polling. This is essential for the speaking indicator and latency display.

**Trade-off**: WebSockets add connection-management complexity (reconnect logic, state) compared to simple HTTP polling. For this single-user tool the complexity is justified; for a multi-user version you'd add connection IDs and per-connection state.

---

## What breaks first at 1,000 concurrent users

**Single-process Python + one audio device.**

- `sounddevice.play()` controls one physical (or virtual) output device. Concurrent playback would corrupt audio.
- A single asyncio event loop handles all WebSocket connections; CPU-bound work (pydub decode, numpy normalization) will block it.

**Fix**: shard by audio device. Run one worker process per virtual-cable device (each with its own event loop and sounddevice context). A Redis queue in front distributes users across workers. For cloud use cases (no hardware audio), replace sounddevice with a WebRTC sender (e.g. `aiortc`) and stream PCM over a data channel.

---

## What to build next

1. **Speech-to-text round-trip** — transcribe what others say via Whisper and display it as captions, completing the accessibility loop.
2. **Mobile UI** — a progressive web app with a floating mic-button overlay that works on iOS/Android.
3. **Offline TTS model** — replace edge-tts with Kokoro or Piper (local neural TTS) for zero-latency offline use.
4. **Live recording demo** — screen capture of the browser + Meet window to show end-to-end audio routing.
