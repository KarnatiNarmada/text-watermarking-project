# Keyed Text Watermarking: Detection, Attacks, and Policy

Course project (Fall 2026). A secret key labels every word **green** or **red**. We watermark
prose by swapping red words for green synonyms, and the detector flags text whose green
fraction exceeds a threshold. Milestone 1 builds and evaluates the detector; Milestone 2 builds
a detection service, attacks it, and writes a deployment policy.

**Status:** Milestone 1 in progress. Detector done; data collection underway.

---

## Setup

Requires Python 3.10+ and Git.

```bash
git clone https://github.com/KarnatiNarmada/text-watermarking-project.git
cd text-watermarking-project
python -m pip install pytest
python -m pytest -q tests/
```

Expected test result: `6 passed`.

### The secret key

The experiment key `key.bin` is **not** in the repository (it is listed in `.gitignore`).
Get it privately from the team and place it in the repository's main folder.
Its fingerprint must be `80a0d545e012`.

The key was generated once, at the start of the project, with `python -m detector.keygen`,
which refuses to overwrite an existing key. **Do not generate a new key.**

Run every command from the repository's main folder.

---

## Repository layout

| Path | Contents |
| --- | --- |
| `detector/scoring.py` | Word processing, `word_color`, `score()` |
| `detector/keygen.py` | One-time key generation (prints a fingerprint) |
| `tests/test_scoring.py` | Detector unit tests |
| `data/` | Passages, metadata, and calibration/evaluation split (in progress) |
| `results/` | All run outputs, including failed attempts |

---

## Word-processing rules

The same rules are used for watermarking and detection (`detector/scoring.py`):

1. Unicode **NFKC** normalization: full-width letters and ligatures become plain letters.
2. **Zero-width characters are removed** (U+200B, U+200C, U+200D, U+2060, U+FEFF).
3. The curly apostrophe (U+2019) becomes a plain apostrophe.
4. **Case-folding** (Unicode-aware lowercasing), so `Book` and `book` are the same word.
5. A word is a run of letters or digits, optionally joined by internal apostrophes:
   `don't` and `o'clock` are one word each. Punctuation, underscores, and whitespace
   separate words.

## Scoring

- `word_color(word, key)` = last byte of `HMAC-SHA256(key, word)` & 1 (1 = green, 0 = red).
- `green_fraction` = green word occurrences / total word occurrences (repeated words count).
- A passage is **flagged only when `green_fraction > threshold`**; a score equal to the
  threshold is not flagged.
- Input with no words raises an error.
- Each score also reports the total and distinct normalized word counts.

---

## Data

_To be completed: sources, passage counts, and split method._

---

## Results

_To be completed after calibration and evaluation._

---

## Contribution statement

| Member | Work | Commits |
| --- | --- | --- |
| Narmada Karnati | Repository setup, detector (word processing, scoring), key generation, tests | [409ceb9](https://github.com/KarnatiNarmada/text-watermarking-project/commit/409ceb9) |
| Jaya Prakash | | |
| Sravya | | |
| Nikitha | | |

To link a commit: GitHub → **Commits** → open the commit → copy its URL.
