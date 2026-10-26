from detector.scoring import word_color
from watermark.changes import changed_words
from watermark.embed import join_passage, replace_word, split_passage
from watermark.synonyms import green_synonyms

KEY = bytes(32)


class FakeSynset:
    def __init__(self, names):
        self.names = names

    def lemma_names(self):
        return self.names


class FakeWordNet:
    """Tiny stand-in for WordNet: lemma -> list of synonym lists, by part of speech."""
    DATA = {
        ("pause", "v"): [["pause", "hesitate", "intermit", "Washington", "cum"]],
        ("lady", "n"): [["lady", "dame", "noblewoman", "gentlewoman", "madam"]],
    }

    def synsets(self, lemma, pos=None):
        return [FakeSynset(n) for n in self.DATA.get((lemma, pos), [])]


def suggestions_over_keys(word):
    """Union of suggestions over several keys (each key makes different words green)."""
    found = set()
    for i in range(20):
        found.update(green_synonyms(word, bytes([i]) * 32, FakeWordNet()))
    return found


def test_suggestions_are_inflected():
    assert suggestions_over_keys("paused") == {"hesitated"}   # rare "intermit" is skipped


def test_plurals_are_inflected():
    assert suggestions_over_keys("ladies") <= {"dames", "noblewomen", "gentlewomen", "madams"}


def test_proper_nouns_and_vulgar_words_skipped():
    found = suggestions_over_keys("paused")
    assert not any(s.lower() in ("washington", "cum") for s in found)


def test_suggestions_are_green():
    for s in green_synonyms("ladies", KEY, FakeWordNet()):
        assert word_color(s, KEY) == 1


def test_no_suggestions_for_function_words():
    assert green_synonyms("was", KEY, FakeWordNet()) == []
    assert green_synonyms("i", KEY, FakeWordNet()) == []


def test_article_fixed():
    assert replace_word("a vast deal", 2, 6, "immense") == "an immense deal"
    assert replace_word("An old house", 3, 6, "big") == "A big house"


def test_titles_do_not_split_sentences():
    paras = split_passage("Mrs. Ferrars came. Mr. Dashwood left.")
    assert paras == [["Mrs. Ferrars came.", "Mr. Dashwood left."]]
    assert join_passage(paras) == "Mrs. Ferrars came. Mr. Dashwood left.\n"


def test_changed_word_count():
    assert changed_words("a b c d", "a x c d") == 1
    assert changed_words("a b c", "a b c d e") == 2
    assert changed_words("same text", "Same, text!") == 0
