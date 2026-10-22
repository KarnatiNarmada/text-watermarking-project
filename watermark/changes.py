"""Count how many words changed between two versions of a passage.

Method: align the two normalized word lists with difflib.SequenceMatcher. Each
non-matching block counts max(words removed, words added), so a one-for-one
swap counts 1, and inserting 2 words counts 2.
"""
import difflib

from detector.scoring import tokenize


def changed_words(before, after):
    a, b = tokenize(before), tokenize(after)
    total = 0
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag != "equal":
            total += max(i2 - i1, j2 - j1)
    return total
