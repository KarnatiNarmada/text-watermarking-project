"""Word processing and scoring for the keyed watermark detector.

The same rules are used for watermarking and detection.
"""
import hmac
import re
import unicodedata

# Invisible characters that take no space but could split or hide words.
ZERO_WIDTH = ["​", "‌", "‍", "⁠", "﻿"]

# A word = letters/digits, optionally joined by internal apostrophes (don't, o'clock).
WORD_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*")


def normalize_text(text):
    """Clean text so different-looking versions of a word become identical."""
    text = unicodedata.normalize("NFKC", text)   # full-width/ligature letters -> plain
    for ch in ZERO_WIDTH:
        text = text.replace(ch, "")               # remove invisible characters
    text = text.replace("’", "'")            # curly apostrophe -> plain
    return text.casefold()                        # Unicode-aware lowercasing


def tokenize(text):
    """Return the list of normalized words in the text."""
    return WORD_RE.findall(normalize_text(text))


def word_color(word, key):
    """1 = green, 0 = red. Pass a word already normalized."""
    return hmac.digest(key, word.encode("utf-8"), "sha256")[-1] & 1


def score(text, key, threshold):
    """Score a passage and decide whether to flag it."""
    words = tokenize(text)
    if not words:
        raise ValueError("Input contains no words.")
    green = sum(word_color(w, key) for w in words)
    fraction = green / len(words)
    return {
        "green_fraction": fraction,
        "flagged": fraction > threshold,          # equal to threshold is NOT flagged
        "green_count": green,
        "total_words": len(words),
        "distinct_words": len(set(words)),
    }


def load_key(path="key.bin"):
    with open(path, "rb") as f:
        key = f.read()
    if len(key) != 32:
        raise ValueError("key.bin must contain exactly 32 bytes.")
    return key