import pytest

from detector.scoring import score, tokenize, word_color

KEY = bytes(32)  # fixed demo key for tests only (not the experiment key)


def test_tokenize_rules():
    assert tokenize("Don't STOP, o’clock!") == ["don't", "stop", "o'clock"]


def test_zero_width_removed():
    assert tokenize("bo​ok") == ["book"]


def test_same_word_same_color():
    assert word_color("book", KEY) == word_color("book", KEY)


def test_empty_input_rejected():
    with pytest.raises(ValueError):
        score("  ... !!! ", KEY, 0.6)


def test_repeated_word_scores_0_or_1():
    result = score("book " * 1000, KEY, 0.6)
    assert result["green_fraction"] in (0.0, 1.0)
    assert result["total_words"] == 1000
    assert result["distinct_words"] == 1


def test_equal_to_threshold_not_flagged():
    green = next(w for w in ["a", "b", "c", "d", "e", "f"] if word_color(w, KEY) == 1)
    red = next(w for w in ["a", "b", "c", "d", "e", "f"] if word_color(w, KEY) == 0)
    result = score(f"{green} {red}", KEY, 0.5)   # exactly 0.5
    assert result["green_fraction"] == 0.5
    assert result["flagged"] is False