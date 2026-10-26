# Threat Model (Milestone 1, Section 4.3)

**Removal:** make an initially flagged, usable watermarked passage stop being flagged while
preserving meaning and readability.
**Forgery:** make unmarked prose become flagged without using the legitimate watermarking
service, while preserving meaning and readability.

**Access levels**

- **None:** knows the algorithm and word rules, but has neither the key nor detector access.
- **Query:** can submit chosen text to the detection service and see its permitted responses
  (score mode or yes/no mode), but cannot read the key or internal state.
- **Key:** has query access and also knows the watermark key, so can compute word colors locally.

Each cell is labeled **Prediction** (reasoning only) or **Measured** (tested in Milestone 2).

---

## Removal row (Narmada, Jaya Prakash)

### Removal, no access (Prediction)

- **Attack:** paraphrase or substitute words without knowing their colors. Each replaced word
  receives a new color that is green or red with about equal probability, so the score drifts
  back toward 0.50. Character-level tricks (changing case, punctuation, or inserting zero-width
  characters) are expected to fail, because our normalization lowercases text, removes
  zero-width characters, and treats punctuation as a separator.
- **Effort:** 0 queries. Without feedback, the attacker must over-edit to be confident. For a
  150-word passage scoring 0.05 above the threshold, about 8 green words must turn red; blind
  replacement of green words succeeds only half the time, so roughly 15 or more substitutions
  are needed, plus a safety margin.
- **Quality:** highest risk of the three, because many words change without guidance.
- **Defense:** set the watermarking target well above the detection threshold so more edits are
  needed; keep normalization that neutralizes character tricks. No defense stops a thorough
  paraphrase, because the watermark lives only in word choice.
- **Attack (round-trip translation):** translate the text into another
  language and back to English with a free translator. Almost every word is
  regenerated, so each new word gets a fresh random color and the score falls
  close to 0.50, like a full paraphrase. Names, numbers, and technical terms
  often survive unchanged and keep their original colors.
- **Effort (round-trip translation):** 0 queries and no skill; free tools do
  it in seconds.
- **Quality (round-trip translation):** meaning is mostly kept, but wording
  can become awkward, and technical terms or tone may change.
- **Attack (padding with normal text):** add new, unwatermarked sentences
  without editing the original. Extra words score about 0.50, which pulls the
  whole passage's average down. For the same 150-word passage at 0.05 above
  the threshold, the attacker needs about 7.5 / (threshold - 0.50) extra
  words, so the closer the threshold is to 0.50, the more padding is needed.
- **Quality (padding):** the original text is untouched, but the passage
  becomes longer and may read as padded or off-topic.
- **Defense (padding):** score the text in smaller windows (for example,
  each paragraph or every 50 words) instead of only the whole passage, so a
  watermarked section is still caught inside padded text.


### Removal, query access (Measured in Milestone 2, Attack 1)

- **Attack:** change one word (or one sentence) at a time and submit the text after each change.
  In score mode, keep changes that lower the score. In yes/no mode, continue until the decision
  becomes "not flagged". Colors can also be learned directly by submitting one word repeated
  (for example "dog dog dog"), whose score is 0 or 1.
- **Effort:** about 10 to 30 queries for a passage close to the threshold, within a 100-query
  budget. A rate limit such as 20 requests per minute increases time, not the number of queries.
- **Quality:** low impact, because only the words that matter are changed.
- **Defense:** rate limits per account, limiting who may query, one account per person,
  monitoring many near-identical submissions, and hiding scores (which slows but does not stop
  the attack, since yes/no responses still leak colors).
- **Attack (many accounts):** the attacker spreads queries across several
  accounts to get around a per-account rate limit, so the same 10 to 30
  queries finish faster.
- **Defense (many accounts):** add a global limit on near-identical texts
  across all accounts, and require identity checks for new accounts.
- **Attack (yes/no mode):** hiding the score makes progress harder to see,
  because the attacker only learns something when the decision flips.
  However, the one-word probe ("dog dog dog") still works, because a
  single-word text is either fully green or fully red, so the yes/no
  answer reveals its color.
- **Defense (yes/no mode):** reject texts that are too short or too
  repetitive (for example, fewer than 20 unique words), so single-word
  probes cannot be used to learn colors.

### Removal, key access (Prediction; not tested)

- **Attack:** compute every word's color locally and replace only green words with natural red
  synonyms until the score falls below the threshold.
- **Effort:** 0 queries (optionally 1 to confirm). The minimum possible number of edits: about 8
  word changes for a 150-word passage 0.05 above the threshold.
- **Quality:** best of the three, because the attacker chooses only the most natural swaps.
- **Defense:** protect the key (few holders, secure storage, separate detection from
  watermarking roles) and replace it if it leaks. Once the key is known, removal cannot be
  prevented.
- **Defense (after a key leak):** switch to a new key immediately and treat
  any detection result after the leak date as untrusted for the old key,
  since anyone holding it could have removed or faked the watermark. Past
  "not flagged" decisions on important cases should be re-checked, and new
  text should be watermarked and detected only with the new key.

**Observation:** removal becomes cheaper as access increases, and passages scoring just above
the threshold are the easiest to unflag. In calibration, careful synonym swaps raised wm004 and
wm005 only to 0.547 and 0.615, so watermarked passages may have a small margin.

---

## Forgery row (Nikitha, Sravya)

### Forgery, no access

_To be completed._

### Forgery, query access (Measured in Milestone 2, Attack 3)

_To be completed._

### Forgery, key access (Measured in Milestone 2, Attack 2)

_To be completed._

---

## Design questions

### Key distribution (Narmada)

_To be completed._

### Context dependence (Jaya Prakash)

_To be completed._

### Digital signatures (Sravya)

_To be completed._
