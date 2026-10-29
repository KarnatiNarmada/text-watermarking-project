# Keyed Text Watermarking: Detection, Attacks, and Policy

Course project (Fall 2026). A secret key labels every word **green** or **red**. We watermark
prose by swapping red words for green synonyms, and the detector flags text whose green
fraction exceeds a threshold. Milestone 1 builds and evaluates the detector; Milestone 2 builds
a detection service, attacks it, and writes a deployment policy.

**Status:** Milestone 1 complete. Settings frozen in `config.json` (commit
[7b58b49](https://github.com/KarnatiNarmada/text-watermarking-project/commit/7b58b49)):
threshold **0.70**, watermarking target **0.75**, time limit **15 minutes**.

---

## Setup

Requires Python 3.10+ and Git.

```bash
git clone https://github.com/KarnatiNarmada/text-watermarking-project.git
cd text-watermarking-project
python -m pip install -r requirements.txt
python -c "import nltk; nltk.download('wordnet')"
python -m pytest -q tests/
```

Expected test result: `14 passed`.

### The secret key

The experiment key `key.bin` is **not** in the repository (it is listed in `.gitignore`).
Get it privately from the team and place it in the repository's main folder.
Its fingerprint must be `80a0d545e012`. The key was generated once with
`python -m detector.keygen`, which refuses to overwrite an existing key.
**Do not generate a new key.** All scoring commands need `key.bin`.

Run every command from the repository's main folder.

---

## Repository layout

| Path | Contents |
| --- | --- |
| `detector/scoring.py` | Word processing, `word_color`, `score()` |
| `detector/keygen.py` | One-time key generation (prints a fingerprint) |
| `data/prepare_data.py` | Downloads books, builds 315 passages, splits by book, writes metadata |
| `data/metadata.csv` | One row per passage: ID, book, length group, set, word counts |
| `data/split_record.json` | Seed, split method, query-forgery selection, per-set summary |
| `data/passages/` | Original passages (`u001`-`u300` unmarked, `wm001`-`wm015` watermarking) |
| `data/watermark/<set>/` | Every watermarking attempt (`wmXXX_aN.txt`) |
| `watermark/embed.py` | Interactive watermarking tool (synonyms, rewrites, color checker, passes) |
| `watermark/synonyms.py` | Green synonym suggestions (inflected, filtered) |
| `watermark/changes.py` | Changed-word counter |
| `watermark/quality_check.py` | Blind quality check (no scores shown) |
| `driver/score_passages.py` | Scores unmarked passages; evaluation requires `config.json` |
| `driver/summarize.py` | Report tables for calibration and evaluation |
| `driver/repetition.py` | Repetition analysis |
| `config.json` | Frozen evaluation settings |
| `results/` | All outputs, including failed attempts |
| `report/threat_model.md` | Threat model and design questions |
| `report/Keyed_Text_Watermarking_Milestone1.docx` | Milestone 1 report |
| `tests/` | Unit tests for the detector and watermarking tool |
| `service/`, `attacks/` | Milestone 2 (not started) |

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

### Sources

All passages come from public-domain [Project Gutenberg](https://www.gutenberg.org) plain-text
editions, downloaded by `data/prepare_data.py` (Gutenberg IDs in parentheses).

**Unmarked, calibration (15 books):** A Tale of Two Cities (98), Adventures of Huckleberry Finn
(76), Anna Karenina (1399), Emma (158), Frankenstein (84), Jane Eyre (1260), Oliver Twist (730),
On the Origin of Species (1228), Pride and Prejudice (1342), The Adventures of Sherlock Holmes
(1661), The Count of Monte Cristo (1184), The Picture of Dorian Gray (174), Walden (205),
War and Peace (2600), Wuthering Heights (768).

**Unmarked, evaluation (15 books):** Crime and Punishment (2554), Dracula (345), Dubliners
(2814), Great Expectations (1400), Gulliver's Travels (829), Heart of Darkness (219),
Metamorphosis (5200), Moby Dick (2701), The Great Gatsby (64317), The Prince (1232),
The Three Musketeers (1257), The Time Machine (35), The War of the Worlds (36),
The Wealth of Nations (3300), Treasure Island (120).

**Watermarking:** Sense and Sensibility (161) for calibration (`wm001`-`wm005`); The Adventures
of Tom Sawyer (74) and The Strange Case of Dr Jekyll and Mr Hyde (43) for evaluation
(`wm006`-`wm015`).

### Passages and split

- 300 unmarked passages (10 per book) in three length groups counted with our word rules:
  short 30-99, medium 100-199, long 200-400 words. 15 watermarking passages of 100-199 words.
- Passages are consecutive whole paragraphs spread through each book, with Gutenberg headers,
  headings, illustrations, and italic underscores removed. All 315 are distinct.
- **Split by book before any scoring** (seeded shuffle, seed 2026): no book is in both sets.
  Calibration: 51 short, 48 medium, 51 long. Evaluation: 49 short, 52 medium, 49 long.
- **Query-forgery passages (Milestone 2):** `wm007`, `wm010`, `wm011`, `wm013`, `wm015`, chosen by
  `random.Random(2026).sample(...)` over the 10 evaluation IDs before scoring.
- The first extraction (on Windows) mishandled line endings; it was fixed and the passages
  regenerated before settings were frozen. The split was unchanged. Limitation: paragraphs under
  8 words are dropped, which occasionally removes short dialogue lines.

---

## How to reproduce

```bash
python -m data.prepare_data                       # 315 passages, metadata, split
python -m driver.score_passages --set calib       # unmarked calibration scores
python -m driver.summarize --set calib            # threshold decision table
python -m watermark.embed wm004 --editor NAME     # watermark one passage
python -m watermark.quality_check wm004 --reviewer NAME   # blind quality check
python -m driver.score_passages --set eval        # requires config.json
python -m driver.summarize --set eval             # evaluation tables
python -m driver.repetition --set eval            # repetition analysis
```

Outputs: `results/calibration_tables.md`, `results/evaluation_tables.md`,
`results/repetition_eval.md`, `results/watermark_log.csv` (every attempt and edit),
`results/quality_checks.csv` (every review).

**Changed-word counting:** original and edited word lists are aligned with
`difflib.SequenceMatcher`; each non-matching block counts max(words removed, words added), so a
one-for-one swap counts 1.

---

## Results (Milestone 1)

Full tables: `results/calibration_tables.md` and `results/evaluation_tables.md`.

| Measurement (evaluation, threshold 0.70) | Result |
| --- | --- |
| Unmarked false-positive rate | 0 / 150 (95% upper bound about 2 to 2.5%) |
| Detection rate on watermarking outputs | 1 / 10 |
| Usable watermarking success rate | 1 / 10 |
| Attempts that reached the 0.75 target | 0 / 10 |

Calibration flagged 2 of 150 unmarked passages at 0.70 (both short). wm006 has two evaluation
attempts; the official result is attempt 1 (abandoned at the first sentence), and attempt 2 is
reported separately.

**Disclosure:** during editing and some quality reviews, team members consulted an AI assistant
for candidate rewrites and wording. The assistant had no access to the key; every change was
scored by the tool.

---

## Contribution statement

Commit links: `https://github.com/KarnatiNarmada/text-watermarking-project/commit/<id>`

| Member | Work | Commits |
| --- | --- | --- |
| Narmada Karnati | Repository setup; detector, key generation, tests; README; line-ending fix and passage regeneration; watermarking tool upgrades; quality-check, summary, and repetition scripts; calibration watermarking wm004-wm005; settings freeze; repetition analysis; quality checks wm006-wm010; evaluation summary; report | [409ceb9](https://github.com/KarnatiNarmada/text-watermarking-project/commit/409ceb9), [5018b3b](https://github.com/KarnatiNarmada/text-watermarking-project/commit/5018b3b), [36d9404](https://github.com/KarnatiNarmada/text-watermarking-project/commit/36d9404), [03299c1](https://github.com/KarnatiNarmada/text-watermarking-project/commit/03299c1), [f656f2a](https://github.com/KarnatiNarmada/text-watermarking-project/commit/f656f2a), [7b58b49](https://github.com/KarnatiNarmada/text-watermarking-project/commit/7b58b49), [04d1440](https://github.com/KarnatiNarmada/text-watermarking-project/commit/04d1440), [79a0017](https://github.com/KarnatiNarmada/text-watermarking-project/commit/79a0017), [6cc7af9](https://github.com/KarnatiNarmada/text-watermarking-project/commit/6cc7af9) |
| Jaya Prakash Annam | Data collection, cleaning, book-level split, forgery selection; threat model removal row extensions; calibration quality checks wm001-wm003; evaluation watermarking wm011-wm015 | [4eb13b8](https://github.com/KarnatiNarmada/text-watermarking-project/commit/4eb13b8), [91cdc2a](https://github.com/KarnatiNarmada/text-watermarking-project/commit/91cdc2a), [bb3cbd2](https://github.com/KarnatiNarmada/text-watermarking-project/commit/bb3cbd2), [02de963](https://github.com/KarnatiNarmada/text-watermarking-project/commit/02de963) |
| Sravya | Watermarking tool and changed-word counter; calibration watermarking wm001-wm003; calibration quality checks wm004-wm005; evaluation watermarking wm006-wm010; log merge | [e60b2f5](https://github.com/KarnatiNarmada/text-watermarking-project/commit/e60b2f5), [05fc7ca](https://github.com/KarnatiNarmada/text-watermarking-project/commit/05fc7ca), [3aede76](https://github.com/KarnatiNarmada/text-watermarking-project/commit/3aede76), [cf9b6e7](https://github.com/KarnatiNarmada/text-watermarking-project/commit/cf9b6e7), [3c3941e](https://github.com/KarnatiNarmada/text-watermarking-project/commit/3c3941e) |
| Nikitha | Scoring script; calibration scoring and re-scoring after the data fix; evaluation scoring; quality checks wm004 (attempt 5) and wm011-wm015 | [3009241](https://github.com/KarnatiNarmada/text-watermarking-project/commit/3009241), [b896a30](https://github.com/KarnatiNarmada/text-watermarking-project/commit/b896a30), [d8918bb](https://github.com/KarnatiNarmada/text-watermarking-project/commit/d8918bb), [b7cb084](https://github.com/KarnatiNarmada/text-watermarking-project/commit/b7cb084), [5edd3a9](https://github.com/KarnatiNarmada/text-watermarking-project/commit/5edd3a9) |
