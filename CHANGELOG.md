# Changelog

All notable changes to this project are documented here.

---

## [1.2.0] — 2024

### Added
- Multilingual translation feature: type in any language and have it spoken in another
- `GET /api/languages` endpoint returning all supported language codes and names
- `backend/translator.py` with `deep-translator` (online) and optional `argostranslate` (offline) support
- Translation preview box in the UI showing `Original → Translated` (fades after 4 s)
- Language dropdowns (From / To) in the Voice Settings card, populated from `/api/languages`
- `tests/test_translator.py` with 5 tests covering same-language no-op (English and non-English), mock translation call, failure fallback, and language list

---

## [1.1.0] — 2024

### Added
- **Browser TTS fallback** — when no virtual audio cable is detected the server sends text chunks to the browser and `window.speechSynthesis` speaks them, so the tool works without VB-Cable by sharing the tab with audio
- **Dual-mode operation** — `audio_output.has_virtual_mic()` selects mode at startup; `/api/status` exposes `browser_tts_mode` flag
- **Tab-sharing modal** — step-by-step instructions for Chrome (Google Meet) and Edge (Microsoft Teams)
- **UI redesign** — glass-morphism dark theme, gradient header, animated waveform speaking badge, sparkline latency chart, light/dark toggle
- **Latency timezone fix** — timestamps stored and displayed in local time rather than UTC offset

---

## [1.0.0] — 2024

### Added
- **Initial MVP**
- FastAPI WebSocket server (`/ws`) accepting `{text, voice, rate, pitch}` JSON messages
- Text chunker splitting on sentence and clause boundaries to minimise first-audio latency
- `edge-tts` primary TTS engine (Microsoft Edge neural voices, free tier)
- `pyttsx3` offline fallback when edge-tts is unavailable
- Quick phrases loaded from `config/quick_phrases.json`, triggerable via keyboard 1–6
- Latency logging to SQLite (`voicy_latency.db`) with `/api/latency` REST endpoint
- 18 automated tests covering chunker, WebSocket flow, failure fallback, stop/cancel, and browser TTS mode
