# Voicy — Type-to-Speak Voice Tool

![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)

Type a message in your browser and have it spoken aloud in a live Google Meet or Microsoft Teams call in near real time.

**What's New** — see the full [CHANGELOG](CHANGELOG.md) for version history.

---

## Live Demo

▶️ [Watch the demo video](https://drive.google.com/file/d/1xC9AHJO-HjgdCKhKVK_jv5syDGYUw4Qm/view?usp=sharing)

---

## How to run

### Prerequisites

- Python 3.11+
- A virtual audio cable (**optional** — the tool auto-detects and falls back to browser TTS mode if none is found):
  - **Windows**: [VB-Cable](https://vb-audio.com/Cable/) (free)
  - **Mac**: [BlackHole](https://existential.audio/blackhole/)
  - **Linux**: PulseAudio virtual sink (`pactl load-module module-null-sink`)
- If a virtual cable is installed, set the microphone input in your Meet/Teams call to the virtual cable device. If not, share your browser tab with audio instead (the UI shows instructions).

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

## Dual-mode operation

Voicy automatically detects whether a virtual audio cable is installed and selects the appropriate mode on startup.

### Mode A — Virtual mic mode (VB-Cable / BlackHole present)

The server detects a virtual audio device at startup (`audio_output.has_virtual_mic()` returns `True`). All TTS synthesis and audio playback happen server-side: edge-tts generates audio, sounddevice plays it to the CABLE Input device, and Meet/Teams picks it up as your microphone when you set your mic to CABLE Output.

No change to the browser is needed in this mode; the UI works exactly as before.

### Mode B — Browser TTS mode (no virtual mic found)

When no virtual device is found (`has_virtual_mic()` returns `False`), the server sets `BROWSER_TTS_MODE = True` and reports `"browser_tts_mode": true` in `/api/status`.

**Server behaviour:** Text chunking still runs (same `chunker.py` logic). Instead of synthesizing audio, the server sends each chunk back to the browser as a JSON WebSocket message: `{"type": "speak", "text": "chunk text here"}`. No edge-tts calls are made and no audio plays server-side.

**Browser behaviour:** On page load the frontend fetches `/api/status`. When `browser_tts_mode` is `true`:

- A persistent amber info banner appears: *"No virtual mic detected. Share this tab with audio in Meet/Teams so others can hear you."*
- The banner contains a **How to share** button that opens a modal with step-by-step tab-audio-sharing instructions for Chrome (Google Meet) and Edge (Microsoft Teams).
- Incoming `{"type":"speak","text":"..."}` WebSocket messages are spoken using `window.speechSynthesis`.
- The voice selector is populated from `speechSynthesis.getVoices()` instead of the server voice list.
- The Stop button also calls `speechSynthesis.cancel()`.

**How to share tab audio in a call:**

| Browser | Steps |
|---|---|
| Chrome (Meet) | Present now → A Chrome tab → select this tab → check *Share tab audio* → Share |
| Edge (Teams) | Share content → Window → select this browser → check *Include system audio* → Share |

---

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

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup instructions, project structure, code style guidelines, and good-first-issue ideas.

---

## What to build next

1. **Speech-to-text round-trip** — transcribe what others say via Whisper and display it as captions, completing the accessibility loop.
2. **Mobile UI** — a progressive web app with a floating mic-button overlay that works on iOS/Android.
3. **Offline TTS model** — replace edge-tts with Kokoro or Piper (local neural TTS) for zero-latency offline use.
4. **Live recording demo** — screen capture of the browser + Meet window to show end-to-end audio routing.
