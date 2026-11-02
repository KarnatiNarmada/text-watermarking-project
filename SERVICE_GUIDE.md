# Detection service – how to use it (Milestone 2)

## Start / reset the service (run before each experiment)
    python -m driver.experiment setup --config A      # score shown, no rate limit
    python -m driver.experiment setup --config B      # score shown, 20 requests/min
    python -m driver.experiment setup --config C      # yes/no only, 20 requests/min
Add `--simulated-clock` to control time; then `python -m driver.experiment advance --seconds 60`.
Setup erases old logs and counters and makes new tokens in `service/state/tokens.json`
(accounts: alice, attacker, attacker2 = submitters; audrey = auditor). Never commit that folder.

## Use it from attack code (the ONLY allowed way)
    from service.client import detect
    r = detect(token, text)   # {"status":"ok","flagged":False,"score":0.512}  (no score in C)
Errors: invalid credentials, not permitted for role, rate limit exceeded (+ retry_after),
input contains no words, input longer than 1000 words.

## Rules
- Files in `attacks/` must not use detector, key.bin, word_color, service.core or driver.
  Only Attack 2 (key forgery) may, and its file names must start with `key_`.
  `pytest tests/test_service.py` checks this automatically.
- Scores are rounded to 3 digits. Logs keep account, time, action, outcome, rate-limit status;
  never the text or the score.

## Proof for the report
    python -m driver.demo_service      # prints 10 PASS lines
