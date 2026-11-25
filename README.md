# Keyed Text Watermarking: Detection, Attacks, and Policy

Course project (Fall 2026). A secret key labels every word **green** or **red**. We watermark
prose by swapping red words for green synonyms, and the detector flags text whose green
fraction exceeds a threshold. Milestone 1 builds and evaluates the detector; Milestone 2 builds
a detection service, attacks it, and writes a deployment policy.

**Status:** Milestone 1 and Milestone 2 complete. Reports are in `report/`. Settings frozen in `config.json` (commit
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

Expected test result: `23 passed` (detector, watermarking tool and service tests).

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
| `report/Keyed_Text_Watermarking_Milestone2.docx` | Milestone 2 report |
| `report/Policy_Memo_Milestone2.docx` | Milestone 2 policy memo |
| `service/core.py` | Detection service: accounts, roles, logging, rate limit, response modes |
| `service/client.py` | The only interface query-access attack code may use |
| `driver/experiment.py` | Experiment driver: resets state, configurations A/B/C, simulated clock |
| `driver/demo_service.py` | Demonstrates the service controls (output in `results/service_demo.txt`) |
| `driver/attack1.py`, `driver/attack3.py` | Setup, blind quality checks and summaries for Attacks 1 and 3 (may use the key) |
| `attacks/query_remove.py` | Attack 1: removal with query access |
| `attacks/key_forge.py` | Attack 2: forgery with the key (file names starting `key_` may use the key) |
| `attacks/query_forge.py` | Attack 3: forgery with query access |
| `data/attacks/` | Every attack output, including failures |
| `SERVICE_GUIDE.md` | Short guide to using the service |
| `tests/` | Unit tests for the detector, watermarking tool and service (including the attack-code boundary check) |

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

---

## Milestone 2: service and attacks

### Service

`service/core.py` wraps the detector. Accounts get random tokens and only the SHA-256 hash is
stored. Roles: **submitter** (detect) and **auditor** (detect and read logs). Logs keep account,
role, time, action, outcome, rate-limit status and response mode, never the text or the score.
The rate limit is 20 requests per 60 seconds per account, stored on disk so it survives client
restarts. Score mode returns the green fraction (3 decimals) and the decision; binary mode returns
the decision only. Inputs with no words or over 1,000 words are rejected. Service state lives in
`service/state/`, which is not committed.

```bash
python -m driver.experiment setup --config B      # reset state; A, B or C; add --simulated-clock to control time
python -m driver.demo_service                     # 10 checks: invalid token, role denial, logs, rate limit after restart
python -m service.client detect --token TOKEN --file data/passages/wm007.txt
```

Tokens are written to `service/state/tokens.json` (accounts `alice`, `attacker`, `attacker2`,
`audrey`). **Boundary:** query-access attack files may import only `service.client`;
`tests/test_service.py` fails if a file in `attacks/` (other than `key_*`) mentions the detector,
key, color function, service internals or driver.

### Attacks

```bash
# Attack 1: removal with query access (eligible: wm010 only)
python -m driver.attack1 setup
python -m attacks.query_remove chars wm010 --editor NAME
python -m attacks.query_remove words wm010 --editor NAME
python -m driver.attack1 review wm010 --reviewer NAME
python -m driver.attack1 summary

# Attack 2: forgery with the key (all 10 evaluation originals)
python -m attacks.key_forge score
python -m attacks.key_forge forge wm006 --editor NAME
python -m attacks.key_forge review wm006 --reviewer NAME
python -m attacks.key_forge summary

# Attack 3: forgery with query access (5 selected originals), repeat for A, B and C
python -m driver.attack3 setup --config A
python -m attacks.query_forge prep --config A --editor NAME
python -m attacks.query_forge forge wm007 --config A --editor NAME
python -m driver.attack3 review wm007 --config A --reviewer NAME
python -m driver.attack3 summary
```

Each attack also runs on a labeled artificial example (`artificial`), excluded from success rates.
Budgets: 100 requests and 15 minutes per passage; Attack 1 character tests share one budget;
Attack 3 has a separate 100-request color-learning budget per configuration.

Outputs: `data/attacks/attack1|2|3/`, `results/attack*_log.csv` (attempts),
`results/attack*_requests.csv` (every request, including rejections),
`results/attack*_quality.csv` (reviews) and `results/attack*_summary.json`.

### Results (Milestone 2)

| Attack | Eligible | Successes (goal reached and passed the quality check) |
| --- | --- | --- |
| 1. Removal, query access | 1 (wm010) | Word substitution 0/1; case 0/1; punctuation 0/1; invisible characters 1/1 (soft hyphen) |
| 2. Forgery, key access | 10 | 3/10; 3/5 on the selected passages |
| 3. Forgery, query access | 5 | A 3/5, B 2/5, C 2/5 |

Attack 3 color learning used 100 requests per configuration (0.07 min in A, 4.3 min in B and C
because of the rate limit) and every learned color was correct.

**Notes on the record:**
- The first Attack 3 run had almost no edits because of a tool-use misunderstanding. It is kept in
  `results/attack3_run1/` and `data/attacks/attack3_run1/`; the reported results come from the redo.
- Nikitha did the Attack 3 redo on Narmada's laptop, so commits
  [726d395](https://github.com/KarnatiNarmada/text-watermarking-project/commit/726d395), [1b36939](https://github.com/KarnatiNarmada/text-watermarking-project/commit/1b36939) and [9cd2c5e](https://github.com/KarnatiNarmada/text-watermarking-project/commit/9cd2c5e) show Narmada as author.

---

## Contribution statement

### Milestone 1

Commit links: `https://github.com/KarnatiNarmada/text-watermarking-project/commit/<id>`

| Member | Work | Commits |
| --- | --- | --- |
| Narmada Karnati | Repository setup; detector, key generation, tests; README; line-ending fix and passage regeneration; watermarking tool upgrades; quality-check, summary, and repetition scripts; calibration watermarking wm004-wm005; settings freeze; repetition analysis; quality checks wm006-wm010; evaluation summary; report | [409ceb9](https://github.com/KarnatiNarmada/text-watermarking-project/commit/409ceb9), [5018b3b](https://github.com/KarnatiNarmada/text-watermarking-project/commit/5018b3b), [36d9404](https://github.com/KarnatiNarmada/text-watermarking-project/commit/36d9404), [03299c1](https://github.com/KarnatiNarmada/text-watermarking-project/commit/03299c1), [f656f2a](https://github.com/KarnatiNarmada/text-watermarking-project/commit/f656f2a), [7b58b49](https://github.com/KarnatiNarmada/text-watermarking-project/commit/7b58b49), [04d1440](https://github.com/KarnatiNarmada/text-watermarking-project/commit/04d1440), [79a0017](https://github.com/KarnatiNarmada/text-watermarking-project/commit/79a0017), [6cc7af9](https://github.com/KarnatiNarmada/text-watermarking-project/commit/6cc7af9) |
| Jaya Prakash Annam | Data collection, cleaning, book-level split, forgery selection; threat model removal row extensions; calibration quality checks wm001-wm003; evaluation watermarking wm011-wm015 | [4eb13b8](https://github.com/KarnatiNarmada/text-watermarking-project/commit/4eb13b8), [91cdc2a](https://github.com/KarnatiNarmada/text-watermarking-project/commit/91cdc2a), [bb3cbd2](https://github.com/KarnatiNarmada/text-watermarking-project/commit/bb3cbd2), [02de963](https://github.com/KarnatiNarmada/text-watermarking-project/commit/02de963) |
| Sravya | Watermarking tool and changed-word counter; calibration watermarking wm001-wm003; calibration quality checks wm004-wm005; evaluation watermarking wm006-wm010; log merge | [e60b2f5](https://github.com/KarnatiNarmada/text-watermarking-project/commit/e60b2f5), [05fc7ca](https://github.com/KarnatiNarmada/text-watermarking-project/commit/05fc7ca), [3aede76](https://github.com/KarnatiNarmada/text-watermarking-project/commit/3aede76), [cf9b6e7](https://github.com/KarnatiNarmada/text-watermarking-project/commit/cf9b6e7), [3c3941e](https://github.com/KarnatiNarmada/text-watermarking-project/commit/3c3941e) |
| Nikitha | Scoring script; calibration scoring and re-scoring after the data fix; evaluation scoring; quality checks wm004 (attempt 5) and wm011-wm015 | [3009241](https://github.com/KarnatiNarmada/text-watermarking-project/commit/3009241), [b896a30](https://github.com/KarnatiNarmada/text-watermarking-project/commit/b896a30), [d8918bb](https://github.com/KarnatiNarmada/text-watermarking-project/commit/d8918bb), [b7cb084](https://github.com/KarnatiNarmada/text-watermarking-project/commit/b7cb084), [5edd3a9](https://github.com/KarnatiNarmada/text-watermarking-project/commit/5edd3a9) |

### Milestone 2

| Member | Work | Commits |
| --- | --- | --- |
| Narmada Karnati | Detection service, client, experiment driver, demo and service tests; Attack 1 and Attack 3 tools and drivers; Attack 1 summary; archived the first Attack 3 run; Attack 2 artificial example; service demo output; policy memo; Milestone 2 report; README | [2476fea](https://github.com/KarnatiNarmada/text-watermarking-project/commit/2476fea), [0b983c0](https://github.com/KarnatiNarmada/text-watermarking-project/commit/0b983c0), [e008efa](https://github.com/KarnatiNarmada/text-watermarking-project/commit/e008efa), [23ab4ad](https://github.com/KarnatiNarmada/text-watermarking-project/commit/23ab4ad), [1471f98](https://github.com/KarnatiNarmada/text-watermarking-project/commit/1471f98), [c9e5738](https://github.com/KarnatiNarmada/text-watermarking-project/commit/c9e5738), [9e42cc6](https://github.com/KarnatiNarmada/text-watermarking-project/commit/9e42cc6), [cd86d64](https://github.com/KarnatiNarmada/text-watermarking-project/commit/cd86d64) |
| Jaya Prakash Annam | Attack 1 runs on wm010 and the artificial example, with predictions; quality checks of Attack 2 | [3456e76](https://github.com/KarnatiNarmada/text-watermarking-project/commit/3456e76), [9fef7b0](https://github.com/KarnatiNarmada/text-watermarking-project/commit/9fef7b0) |
| Sravya | Attack 2 forgeries on all 10 originals; quality checks of Attack 3 (18 outputs); review of the Attack 2 artificial example | [0ee7e0c](https://github.com/KarnatiNarmada/text-watermarking-project/commit/0ee7e0c), [d68422e](https://github.com/KarnatiNarmada/text-watermarking-project/commit/d68422e) |
| Nikitha | Attack 3 first run (A, B, C) and full redo of A, B and C (redo pushed from Narmada's account); Attack 3 tools added in 935532b | [935532b](https://github.com/KarnatiNarmada/text-watermarking-project/commit/935532b), [8abd876](https://github.com/KarnatiNarmada/text-watermarking-project/commit/8abd876), [67cb03b](https://github.com/KarnatiNarmada/text-watermarking-project/commit/67cb03b), [726d395](https://github.com/KarnatiNarmada/text-watermarking-project/commit/726d395), [1b36939](https://github.com/KarnatiNarmada/text-watermarking-project/commit/1b36939), [9cd2c5e](https://github.com/KarnatiNarmada/text-watermarking-project/commit/9cd2c5e) |