# Voicy — Type-to-Speak Voice Tool

![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)
![Tests](https://img.shields.io/badge/tests-23%20passing-brightgreen)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.111%2B-teal)

Type a message in your browser and have it spoken aloud in a live Google Meet or Microsoft Teams call in near real time. Supports **10 languages** with real-time translation, **dual-mode audio** (virtual mic or browser speech), and **streaming TTS** that starts on the first clause.

---

## Live Demo

▶️ [Watch the demo video](https://drive.google.com/file/d/1xC9AHJO-HjgdCKhKVK_jv5syDGYUw4Qm/view?usp=sharing)

---

## Features

- **Streaming TTS** — speech starts on the first clause, not after the full message
- **Real-time translation** — 10 languages via Google Translate, no API key needed
- **Dual-mode audio** — auto-detects VB-Cable/BlackHole; falls back to browser `speechSynthesis`
- **Quick phrases** — 6 one-click phrases with number key shortcuts (1–6)
- **Stop button** — cuts speech instantly (Esc key)
- **Voice selector** — 3 neural voices (Guy US, Jenny US, Ryan GB)
- **Speed & pitch sliders** — adjust delivery in real time
- **Latency monitor** — logs Enter → first audio in SQLite, shown as live table + sparkline
- **Graceful failure** — TTS timeout (5s), one retry, pyttsx3 offline fallback, clear UI error
- **Dark/light mode** — glassmorphism UI, dark by default
- **23 passing tests**

---

## How to run

### Prerequisites

- Python 3.11+
- A virtual audio cable (**optional** — auto-detects and falls back to browser TTS mode if none found):
  - **Windows**: [VB-Cable](https://vb-audio.com/Cable/) (free)
  - **Mac**: [BlackHole](https://existential.audio/blackhole/)
  - **Linux**: `pactl load-module module-null-sink`
- If a virtual cable is installed, set your Meet/Teams microphone to the virtual cable device.
- If not, share your browser tab with audio into the call (the UI shows step-by-step instructions).

### Start the server

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

Open [http://localhost:8000](http://localhost:8000) in Chrome or Edge.

### API docs (Swagger UI)

```
http://localhost:8000/docs
```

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
  │  (WebSocket — text + voice + lang settings)
  ▼
FastAPI /ws
  │
  ├─► Translator       deep-translator (Google Translate, free, no API key)
  │                    argostranslate  (offline fallback, optional)
  │                    10 languages: EN ES FR DE HI JA ZH AR PT IT
  │
  ├─► Chunker          splits on clause boundaries (. ! ? ; ,)
  │                    "Hello, world. How are you?" →
  │                    ["Hello,", "world.", "How are you?"]
  │
  ├─► TTS Engine       edge-tts  (primary — Microsoft neural voices, streams MP3)
  │                    pyttsx3   (fallback — offline WAV)
  │
  ├─► Audio Output     decodes MP3 → float32 PCM
  │                    sounddevice.play() → virtual mic device
  │                    ── OR ──
  │                    {"type":"speak","text":"chunk"} → browser speechSynthesis
  │
  └─► Virtual Mic / Browser Tab Audio ──► Meet / Teams

Browser ──(POST /api/stop)──► asyncio.Event ──► cancel chunks + sounddevice.stop()
Browser ──(GET /api/latency)──► SQLite voicy_latency.db
```

Full pipeline diagram with Mermaid: [docs/architecture.md](docs/architecture.md)

---

## Dual-mode operation

Voicy auto-detects at startup whether a virtual audio cable is installed.

| | Mode A — Virtual mic | Mode B — Browser TTS |
|---|---|---|
| **When** | VB-Cable / BlackHole found | No virtual device found |
| **TTS runs** | Server-side (edge-tts) | Browser (`speechSynthesis`) |
| **Audio path** | sounddevice → CABLE Input → Meet/Teams mic | Browser tab audio → share tab with audio |
| **Setup needed** | Set Meet/Teams mic to CABLE Output | Present → Chrome tab → check "Share tab audio" |

---

## Translation

Select a **From** and **To** language in the Voice Settings panel. When they differ, text is translated before chunking and TTS. A preview box shows the original and translated text, fading after 4 seconds.

**Supported languages:** English · Spanish · French · German · Hindi · Japanese · Chinese · Arabic · Portuguese · Italian

Translation uses `deep-translator` (wraps Google Translate, free, no API key). If translation fails for any reason, the original text is spoken — the pipeline never crashes on a translation error.

---

## API reference

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Serves the web UI |
| `GET` | `/api/status` | Server health, TTS engine, audio device, browser TTS mode |
| `GET` | `/api/latency` | Last 20 latency measurements from SQLite |
| `POST` | `/api/stop` | Cancel current speech immediately |
| `GET` | `/api/phrases` | Quick phrase list from config |
| `GET` | `/api/languages` | Supported translation languages |
| `WS` | `/ws` | Main speak pipeline (text in, audio/chunks out) |
| `GET` | `/docs` | Swagger UI (interactive API docs) |

---

## Design decisions

### 1. edge-tts vs alternatives

| | edge-tts | Google TTS | pyttsx3 |
|---|---|---|---|
| Cost | Free | Pay-per-character | Free |
| Quality | High (Neural) | High | Low–Medium |
| Requires internet | Yes | Yes | No |
| Streams | Yes (async chunks) | No | No |

**Trade-off:** edge-tts gives neural quality at zero cost but needs internet. pyttsx3 covers offline use at lower quality.

### 2. Chunking strategy

Split on `.!?;,` so TTS starts on the first clause. A 20-word sentence is audible within ~300–600 ms of pressing Enter. Trade-off: commas cause slight pauses; a 3-character merge rule avoids orphaned punctuation.

### 3. WebSocket vs HTTP polling

WebSocket gives the server a push channel for `speaking:start`, `latency`, `translated`, and `speaking:done` without polling. Essential for the speaking indicator and translation preview. Trade-off: reconnect logic adds complexity vs plain HTTP polling.

---

## What breaks first at 1,000 concurrent users

- `sounddevice.play()` controls one physical device — concurrent playback corrupts audio
- One asyncio event loop handles all connections; CPU-bound pydub/numpy work blocks it
- Google Translate rate-limits aggressive use

**Fix:** One worker process per virtual-cable device, Redis queue in front. For cloud: replace sounddevice with WebRTC (`aiortc`). Cache translations with Redis to avoid repeated Google Translate calls.

---

## What to build next

1. **Speech-to-text** — transcribe what others say via Whisper, display as captions
2. **More languages** — expand to 50+ via argostranslate offline models
3. **Mobile PWA** — floating overlay for iOS/Android
4. **Offline TTS** — replace edge-tts with Kokoro or Piper for zero-latency local synthesis
5. **Render/Railway deploy** — one-click cloud deploy, shareable URL

---

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup instructions, project structure, and good-first-issue ideas.

---

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for full version history.

---

## License

[MIT](LICENSE) © 2024 Abhishek Kumar
