# Contributing to Voicy

## Project overview

Voicy is a type-to-speak accessibility tool that lets you type a message in your browser and have it spoken aloud in a live Google Meet or Microsoft Teams call in near real time. It supports a dual operating mode — server-side audio via a virtual microphone (VB-Cable / BlackHole) and browser TTS fallback when no virtual cable is present — plus multilingual translation so you can type in one language and speak in another.

---

## Prerequisites

- **Python 3.11+**
- **VB-Cable** (optional) — a free virtual audio cable for Windows that lets the server route speech directly into your microphone. Download from [vb-audio.com/Cable](https://vb-audio.com/Cable/). Without it the tool falls back to browser TTS mode automatically.

---

## Local setup

```bash
# 1. Clone the repository
git clone https://github.com/your-username/voicy_project.git
cd voicy_project

# 2. Create and activate a virtual environment
python -m venv .venv
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
source .venv/bin/activate

# 3. Install dependencies
pip install -r backend/requirements.txt

# 4. Start the development server
cd backend
uvicorn main:app --reload
# Open http://localhost:8000 in your browser

# 5. Run the tests
# From the project root:
# Windows (PowerShell)
$env:PYTHONPATH = "backend"
pytest tests/ -v

# macOS / Linux
PYTHONPATH=backend pytest tests/ -v
```

---

## Project structure

| Path | Description |
|---|---|
| `backend/main.py` | FastAPI app — WebSocket handler, REST endpoints, lifespan startup |
| `backend/chunker.py` | Splits text on sentence/clause boundaries for low-latency TTS |
| `backend/tts_engine.py` | edge-tts primary synthesis + pyttsx3 fallback |
| `backend/audio_output.py` | Detects virtual mic device and plays decoded audio via sounddevice |
| `backend/latency_tracker.py` | Records first-audio latency to SQLite and exposes query helpers |
| `backend/translator.py` | Translates text with deep-translator (online) or argostranslate (offline) |
| `backend/requirements.txt` | Python dependencies |
| `frontend/index.html` | Single-page UI — compose, voice settings, translation, latency monitor |
| `config/quick_phrases.json` | Pre-configured quick-phrase list (1–6 hotkeys) |
| `tests/` | pytest test suite (18+ tests) |
| `docs/architecture.md` | Architecture notes and design decisions |

---

## How to submit a PR

1. **Fork** the repository on GitHub.
2. **Create a branch** from `main` with a short descriptive name: `git checkout -b feat/add-whisper-captions`.
3. **Commit** your changes with a conventional prefix (`feat:`, `fix:`, `chore:`, `docs:`, `refactor:`).
4. **Push** your branch: `git push origin feat/add-whisper-captions`.
5. **Open a pull request** against `main`. Describe what changed and why, and reference any related issue.
6. All existing tests must pass. Add tests for new behaviour where practical.

---

## Code style

Follow the existing patterns in the file you are editing — no formatter is required. A few guidelines to keep things consistent:

- Use `async def` for I/O-bound functions; run synchronous third-party calls in `asyncio.get_event_loop().run_in_executor()`.
- Keep error handling in the TTS/translation pipeline non-fatal: log a warning and return the original text or a sensible default rather than raising.
- Match the naming and docstring style already in the file you are touching.
- Do not add dependencies without a good reason; note them in `requirements.txt` and in your PR description.

---

## Good first issues

Looking for a place to start? Here are three well-scoped ideas:

1. **Add more voices** — extend the `VOICES` dict in `backend/tts_engine.py` with additional edge-tts neural voices (e.g. regional English variants, more European languages). Update the frontend voice dropdown labels to match.

2. **Add more quick phrases** — add useful pre-configured phrases to `config/quick_phrases.json` for common meeting scenarios (e.g. "Could you please repeat that?", "I'll follow up by email.", "Thanks, I'll take a look."). No code change needed — just the JSON file.

3. **Improve chunking** — the chunker in `backend/chunker.py` splits on punctuation. Consider adding logic to avoid splitting inside quoted strings, inside parentheses, or on abbreviations like "Dr." or "e.g." — improvements should keep all existing chunker tests passing and add new ones.
