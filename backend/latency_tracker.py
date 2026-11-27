"""
latency_tracker.py - SQLite-backed latency logging for TTS pipeline.

Records the time from WebSocket message receipt to first audio output
so users can see how responsive the pipeline is.
"""

import time
import datetime
import aiosqlite
from typing import List, Dict, Any

DB_PATH = r"c:\Users\abhishek\Documents\voicy_project\voicy_latency.db"


async def init_db() -> None:
    """Create the latency_log table if it does not exist."""
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS latency_log (
                id              INTEGER PRIMARY KEY,
                session_id      TEXT,
                ws_received_at  REAL,
                first_audio_at  REAL,
                latency_ms      REAL,
                tts_engine      TEXT,
                timestamp       TEXT
            )
            """
        )
        await db.commit()


async def record(
    session_id: str,
    ws_received_at: float,
    first_audio_at: float,
    tts_engine: str,
) -> None:
    """Insert one latency measurement row."""
    latency_ms = (first_audio_at - ws_received_at) * 1000
    timestamp = datetime.datetime.utcnow().isoformat()
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO latency_log
                (session_id, ws_received_at, first_audio_at, latency_ms, tts_engine, timestamp)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (session_id, ws_received_at, first_audio_at, latency_ms, tts_engine, timestamp),
        )
        await db.commit()


async def get_last_n(n: int = 20) -> List[Dict[str, Any]]:
    """Return the last n rows from latency_log ordered by id desc."""
    async with aiosqlite.connect(DB_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM latency_log ORDER BY id DESC LIMIT ?", (n,)
        ) as cursor:
            rows = await cursor.fetchall()
    return [dict(row) for row in rows]
