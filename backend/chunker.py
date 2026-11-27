"""
chunker.py - Phrase/sentence chunker for near-real-time TTS streaming.

Splits text on clause/sentence boundaries so TTS can start on the first
chunk before the full message is synthesized.
"""

import re
from typing import List


def chunk_text(text: str) -> List[str]:
    """
    Split text on clause boundaries into non-empty stripped chunks.

    Sentence-enders (.  !  ?  ;) are kept attached to the left chunk.
    Commas act as clause separators (comma stays with left chunk).
    Chunks shorter than 3 chars are merged into the previous chunk.
    Returns [] for empty input.
    """
    if not text or not text.strip():
        return []

    # Split keeping the delimiter attached to the left side.
    # Pattern: split after . ! ? ; or after ,
    # We use a regex that splits on the character *after* a delimiter.
    raw_parts: List[str] = re.split(r'(?<=[.!?;,])\s*', text)

    chunks: List[str] = []
    for part in raw_parts:
        stripped = part.strip()
        if stripped:
            chunks.append(stripped)

    if not chunks:
        return [text.strip()] if text.strip() else []

    # Merge chunks that are too short (< 3 chars) into the previous chunk.
    merged: List[str] = []
    for chunk in chunks:
        if merged and len(chunk) < 3:
            merged[-1] = merged[-1] + " " + chunk
        else:
            merged.append(chunk)

    # Final pass: strip and drop empties.
    result = [c.strip() for c in merged if c.strip()]
    return result if result else ([text.strip()] if text.strip() else [])
