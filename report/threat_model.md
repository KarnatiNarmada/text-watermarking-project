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

### Removal, key access (Prediction; not tested)

- **Attack:** compute every word's color locally and replace only green words with natural red
  synonyms until the score falls below the threshold.
- **Effort:** 0 queries (optionally 1 to confirm). The minimum possible number of edits: about 8
  word changes for a 150-word passage 0.05 above the threshold.
- **Quality:** best of the three, because the attacker chooses only the most natural swaps.
- **Defense:** protect the key (few holders, secure storage, separate detection from
  watermarking roles) and replace it if it leaks. Once the key is known, removal cannot be
  prevented.

**Observation:** removal becomes cheaper as access increases, and passages scoring just above
the threshold are the easiest to unflag. In calibration, careful synonym swaps raised wm004 and
wm005 only to 0.547 and 0.615, so watermarked passages may have a small margin.

---

## Forgery row (Nikitha, Sravya)

> DRAFT for Nikitha and Sravya to review, correct, and extend.

### Forgery, no access (Prediction)

- **Attack:** without the key or the detector, the attacker cannot tell which words are green.
  Random substitutions leave the expected score at about 0.50, so there is no reliable way to
  raise it. The only options are luck: writing very repetitive text (a few words repeated many
  times, so the score swings far from 0.50, up or down) or relying on the passages that are
  already flagged by chance.
- **Effort:** 0 queries, but no way to check success. The success chance is roughly the
  false-positive rate for that kind of text (2 of 150 unmarked calibration passages at 0.70).
- **Quality:** repetitive text is unreadable; ordinary text is unchanged but almost never flagged.
- **Defense:** keep the key secret, choose a high threshold, and do not judge very short or very
  repetitive texts.

### Forgery, query access (Measured in Milestone 2, Attack 3)

- **Attack:** learn word colors through the detector, then replace red words with green
  synonyms. Submitting one word repeated (for example "garden garden garden") scores 0 or 1, so
  even a yes/no response reveals that word's color. Hiding the score does not help, and a minimum
  word count does not help either, because the word can be repeated as many times as required.
- **Effort:** about 1 query per word whose color is learned, plus a few queries per passage to
  confirm. A 100-query preparation budget reveals about 100 colors, which can be reused across
  passages. A rate limit increases time, not the number of queries.
- **Quality:** the same limits as legitimate watermarking: natural green synonyms are scarce, so
  reaching the threshold without hurting readability is hard (our calibration edits added only
  +0.01 to +0.06).
- **Defense:** limit who may query, rate-limit per account and per person, reject or log
  submissions with very few distinct words (the repeated-word probe), and monitor accounts that
  submit many near-identical texts.

### Forgery, key access (Measured in Milestone 2, Attack 2)

- **Attack:** compute colors locally and replace red words with green synonyms, exactly as our
  legitimate watermarking tool does.
- **Effort:** 0 queries. Editing effort equals legitimate watermarking (about 5 to 15 minutes per
  passage in calibration).
- **Quality:** the same as legitimate watermarking, because it is the same procedure.
- **Defense:** none once the key is known: a forged output cannot be distinguished from a
  legitimate one. The operator must protect the key, replace it after a leak, and treat flags
  made after the leak as unreliable.

**Observation:** with the key, forgery is exactly as easy as legitimate watermarking. Our
calibration shows legitimate watermarking rarely exceeded 0.70, so forgery is limited by the
same difficulty, not by any security property of the scheme.

---

## Design questions

### Key distribution (Narmada)

> DRAFT to review and extend.

- **Who holds the key:** watermarking and local detection both need the key, and anyone who can
  compute colors can also forge or remove watermarks. So only the operator's detection service
  should hold the key. Everyone else (teachers, reviewers, students) should submit queries to the
  service instead of detecting locally.
- **What the operator sees:** the service must read the full submitted text to score it. The
  operator can therefore access document content during detection. Our service logs only the
  account, time, outcome, and rate-limit status, not the text.
- **Independent review of a disputed result:** a trusted third party (for example a university
  integrity office) could hold a sealed copy of the key and rerun the detector on the disputed
  text, then report the score and the per-word colors for that text only. Revealing colors for
  one passage leaks only those words' colors, not the whole key. Alternatively, keys can be
  replaced regularly and old keys published after retirement, so past results can be checked by
  anyone without weakening current detection.

### Context dependence (Jaya Prakash)

> DRAFT for Jaya Prakash to review and extend.

In a context-dependent scheme (as in Kirchenbauer et al.), a word's color depends on the previous
word as well, for example HMAC(key, previous word + word).

- **Repeated-word probe:** "garden garden garden" would reveal only the color of "garden" after
  "garden", not after other words. Learning useful colors would require querying word pairs, so
  the number of queries grows from about the vocabulary size to about its square. Query-access
  forgery and removal become much more expensive.
- **Key access:** unchanged. With the key, the attacker computes pair colors locally.
- **Editing:** changing one word changes the colors of two positions (that word and the next), so
  both watermarking and removal edits have wider effects. Removal by random paraphrase becomes
  easier, because each change re-randomizes two colors.
- **Repetition and false positives:** frequent words such as "the" would get different colors in
  different contexts, so a few common words would no longer shift every passage in the same
  direction. Unmarked scores would vary less, which should reduce false positives at the same
  threshold.

### Digital signatures (Sravya)

> DRAFT for Sravya to review and extend.

- **How signing works:** the source computes a signature over the exact text with a private key;
  anyone can verify it with the matching public key. Verification proves that whoever holds the
  private key signed this exact text.
- **Editing:** a signature breaks after any change, even one character. A watermark is in the
  words themselves, so it can survive small edits partly, but it also fades with paraphrasing.
- **Key compromise:** if a signing key leaks, an attacker can sign anything; certificates can be
  revoked, and verification never needs the private key. Our watermark uses one secret key for
  both watermarking and detection, so whoever can detect locally can also forge and remove.
- **What verification establishes:** a valid signature shows the text came unchanged from the
  key holder; a missing signature proves nothing. A watermark flag only means the text is unusually
  green: it can be a false positive, and neither method proves who actually wrote the text.
