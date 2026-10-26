"""Green synonym suggestions for the watermarking tool.

Improvements over plain WordNet lookups (chosen during calibration):
- Inflects suggestions to match the original word: "paused" -> "hesitated", not "hesitate".
- Uses only WordNet senses with the same part of speech as the original word.
- Gives no suggestions for function words ("I", "was", "the"), which WordNet maps to
  nonsense such as "Unity" or "Washington".
- Skips proper nouns, abbreviations, multi-word phrases, and vulgar words.
"""
from lemminflect import getAllInflections, getAllLemmas, getInflection

from detector.scoring import tokenize, word_color

MAX_SUGGESTIONS = 5

# Function words: substitutes for these are almost never natural.
STOPWORDS = set("""
a an the and or but nor so yet for of in on at by to from with without within into onto upon
over under about above below after before since until till than as like through during
i me my mine myself we us our ours ourselves you your yours yourself yourselves he him his
himself she her hers herself it its itself they them their theirs themselves one ones
this that these those who whom whose which what where when why how there here
is am are was were be been being have has had having do does did doing
will would shall should can could may might must ought
not no yes all any some each every either neither both few many much more most other
such own same only very too just also then now again once ever never still
if whether though although because while
""".split())

# Words that should never be suggested.
BLOCKED = set("""
cum ejaculate fuck fucking screw shit crap piss ass arse bitch bastard bugger hump bonk
shag jizz dick cock prick pussy tits whore slut nigger fag faggot retard spunk wank
""".split())

INFLECTED_TAGS = {"VBD", "VBN", "VBG", "VBZ", "NNS", "JJR", "JJS", "RBR", "RBS"}
UPOS_TO_WORDNET = {"VERB": ["v"], "AUX": ["v"], "NOUN": ["n"], "ADJ": ["a", "s"], "ADV": ["r"]}


def readings(word):
    """Possible (lemma, inflection tag or None, wordnet parts of speech) for a word."""
    out = []
    for upos, lemmas in getAllLemmas(word).items():
        if upos not in UPOS_TO_WORDNET:
            continue
        for lemma in lemmas:
            tag = None
            if word != lemma:
                forms = getAllInflections(lemma, upos=upos)
                matches = [t for t, words in forms.items() if word in words and t in INFLECTED_TAGS]
                if not matches:
                    continue
                tag = matches[0]
            out.append((lemma, tag, UPOS_TO_WORDNET[upos]))
    if not out:                                  # unknown to the inflection list: plain lookup
        out.append((word, None, [None]))
    return out


def acceptable(candidate):
    return (candidate.isalpha() and candidate.islower() and len(candidate) >= 3
            and candidate not in BLOCKED)


def green_synonyms(word, key, wordnet):
    """Natural-form, same-part-of-speech WordNet synonyms of `word` that are green."""
    if word in STOPWORDS:
        return []
    found = []
    for lemma, tag, poses in readings(word):
        for pos in poses:
            for synset in wordnet.synsets(lemma, pos=pos):
                for name in synset.lemma_names():
                    if not acceptable(name) or name in (lemma, word):
                        continue
                    if tag:
                        # inflect_oov=False: skip rare words instead of guessing a spelling
                        forms = getInflection(name, tag=tag, inflect_oov=False)
                        if not forms:
                            continue                 # cannot form it correctly: skip
                        name = forms[0]
                    toks = tokenize(name)
                    if (len(toks) == 1 and toks[0] != word and name not in found
                            and name not in BLOCKED and word_color(toks[0], key) == 1):
                        found.append(name)
                    if len(found) >= MAX_SUGGESTIONS:
                        return found
    return found
