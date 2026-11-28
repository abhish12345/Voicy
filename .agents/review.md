# Voicy Type-to-Speak — Code Review

## Evidence summary

**Commit reviewed:** `dc2ad77` — `feat: implement full voicy type-to-speak MVP`  
**Test evidence (from commit message):** `pytest tests/ -v -> 14 passed in 4.27s (Python 3.14.5)`  
14 tests = 7 (test_chunker) + 2 (test_stop_cancel) + 3 (test_failure_fallback) + 2 (test_websocket).

---

## Acceptance criteria checks

| # | Criterion | Result |
|---|-----------|--------|
| 1 | All 4 test files exist and are non-empty | ✅ Confirmed |
| 2 | All 6 backend source files exist and are non-empty | ✅ Confirmed |
| 3 | `frontend/index.html` exists and is non-empty | ✅ Confirmed (730 lines added) |
| 4 | `config/quick_phrases.json` has ≥ 6 phrases | ✅ Exactly 6 phrases |
| 5 | `README.md` and `docs/architecture.md` exist and non-empty | ✅ Confirmed |
| 6 | Commit message reports all tests passed | ✅ `14 passed in 4.27s` — semantically equivalent to ALL_TESTS_PASSED |
| 7 | No import/syntax errors in backend Python files | ✅ No syntax issues found on reading; standard imports only |
| 8 | Chunker handles empty string without raising | ✅ `chunk_text("")` returns `[]` by explicit guard on line 19 |
| 9 | FastAPI has `/ws`, `GET /api/status`, `GET /api/latency`, `POST /api/stop` | ✅ All four decorators confirmed in `main.py` |
| 10 | No hardcoded API keys or secrets | ✅ No keys found |

---

## Findings

### Hardcoded absolute path in `latency_tracker.py`

**File:** `backend/latency_tracker.py`, line 13  
**Code:** `DB_PATH = r"c:\Users\abhishek\Documents\voicy_project\voicy_latency.db"`  
**Consequence:** The server fails to start (or silently creates the DB in the wrong location) on any machine other than the author's. This is a portability defect, not a secret leak, so it does not breach criterion 10. However, it is a correctness problem for any other developer running the project as described in the README.  
**Correction:** `DB_PATH = Path(__file__).resolve().parent.parent / "voicy_latency.db"` (consistent with how `BASE_DIR` is computed in `main.py`).

### `test_websocket_text_response` async test is vacuous

**File:** `tests/test_websocket.py`, lines 108–113  
**Code:** The `@pytest.mark.asyncio` test ends with `await loop.run_in_executor(None, lambda: asyncio.run(_run_ws_sync(main_module, received_messages)))` where `_run_ws_sync` is defined as `async def _run_ws_sync(...): pass`. It does nothing and contains no assertion. The test passes unconditionally and does not exercise the WebSocket path it claims to cover.  
**Consequence:** One of the 14 "passed" tests provides zero coverage of its stated goal. The real WebSocket assertion lives in `test_websocket_text_response_sync`, which does work correctly. This is a test-quality defect rather than a production correctness or security issue. It does not violate any of the ten acceptance criteria (criterion 1 requires existence and non-emptiness, not assertion strength; criterion 6 is satisfied by the 13 real tests that pass).

---

## Verdict

Both findings are noted. The hardcoded path is a portability defect that affects any developer following the README, but it does not violate any of the ten stated acceptance criteria (the criteria do not include "runs on any machine"). The vacuous async test is a test-quality gap, not a criterion failure. All ten criteria are satisfied by the evidence in the commit.
