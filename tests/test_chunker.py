"""
test_chunker.py - Unit tests for the phrase/sentence chunker.
"""

import sys
import os

# Allow importing from backend without installing the package
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))

from chunker import chunk_text


# ---------------------------------------------------------------------------
# 1. Empty string
# ---------------------------------------------------------------------------

def test_empty_string():
    assert chunk_text("") == []


# ---------------------------------------------------------------------------
# 2. Single sentence with no boundary
# ---------------------------------------------------------------------------

def test_single_sentence():
    result = chunk_text("Hello world")
    assert result == ["Hello world"]


# ---------------------------------------------------------------------------
# 3. Comma split
# ---------------------------------------------------------------------------

def test_comma_split():
    result = chunk_text("Hello, world")
    assert result == ["Hello,", "world"]


# ---------------------------------------------------------------------------
# 4. Period split
# ---------------------------------------------------------------------------

def test_period_split():
    result = chunk_text("Hello. World.")
    assert result == ["Hello.", "World."]


# ---------------------------------------------------------------------------
# 5. Mixed punctuation — at least 3 chunks, all non-empty
# ---------------------------------------------------------------------------

def test_mixed_punctuation():
    result = chunk_text("Wait; I see. Yes, no!")
    assert len(result) >= 3
    assert all(chunk for chunk in result)


# ---------------------------------------------------------------------------
# 6. No empty chunks in result for a variety of inputs
# ---------------------------------------------------------------------------

def test_no_empty_chunks():
    test_inputs = [
        "Hello, world.",
        "One. Two. Three!",
        "A, B, C, D",
        "   spaces   ,   around   ",
        "End with comma,",
        "Multiple... dots...",
        "Hello world",
        "!",
    ]
    for text in test_inputs:
        result = chunk_text(text)
        for chunk in result:
            assert chunk != "", f"Empty chunk found in result for input: {text!r} -> {result}"


# ---------------------------------------------------------------------------
# 7. Long run-on with 10+ commas — multiple non-empty chunks
# ---------------------------------------------------------------------------

def test_long_runon():
    text = "one, two, three, four, five, six, seven, eight, nine, ten, eleven"
    result = chunk_text(text)
    assert len(result) > 1, "Expected multiple chunks from comma-heavy text"
    assert all(chunk for chunk in result), "All chunks should be non-empty"
