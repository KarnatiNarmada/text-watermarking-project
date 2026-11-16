"""Attack 1: remove the watermark using ONLY service queries (Section 5.2).

Query access: this file talks to the service through service.client and nothing else.
It never reads the secret key, never computes word colors, and never uses the
watermarking records from Milestone 1.

Run from the repository's main folder (after the setup step in ATTACK1 instructions):
    python -m attacks.query_remove words wm010 --editor JayaPrakash
    python -m attacks.query_remove chars wm010 --editor JayaPrakash
    python -m attacks.query_remove words artificial --editor JayaPrakash   # labeled demo
    python -m attacks.query_remove chars artificial --editor JayaPrakash

"words": swap words or rewrite sentences; every check costs one service request and
         shows the returned score. Keep a change only if it lowers the score.
"chars": three separate character tests (letter case, punctuation, invisible characters),
         each starting from a fresh copy. You write a prediction before each test.

Budgets (set before the attack): 100 requests and 15 minutes for "words"; one shared
100 requests and 15 minutes for the three "chars" tests. Every request is logged,
including rejected ones.
"""
import argparse
import csv
import json
import os
import re
import time
from datetime import datetime

from service.client import detect
from watermark.synonyms import BLOCKED, STOPWORDS, acceptable, readings

BUDGET_REQUESTS = 100
BUDGET_MINUTES = 15
OUT_DIR = os.path.join("data", "attacks", "attack1")
REQUESTS_LOG = os.path.join("results", "attack1_requests.csv")
LOG = os.path.join("results", "attack1_log.csv")
TOKENS = os.path.join("service", "state", "tokens.json")

# Public word rule (from the README): letters/digits joined by internal apostrophes.
WORD_RE = re.compile(r"[^\W_]+(?:['’][^\W_]+)*")
SENTENCE_RE = re.compile(
    r"(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)"
    r"(?<=[.!?\"'”])\s+(?=[A-Z\"'“])"
)


class OutOfBudget(Exception):
    pass


def input_file(pid):
    if pid == "artificial":
        return os.path.join(OUT_DIR, "artificial_input.txt")
    return os.path.join("data", "watermark", "evaluation", f"{pid}_a1.txt")


def append_csv(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def save_output(pid, variant, text):
    os.makedirs(OUT_DIR, exist_ok=True)
    n = 1
    while os.path.exists(os.path.join(OUT_DIR, f"{pid}_{variant}_a{n}.txt")):
        n += 1
    path = os.path.join(OUT_DIR, f"{pid}_{variant}_a{n}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path.replace(os.sep, "/"), n


class Session:
    """Counts requests and time against one budget, and logs every request."""

    def __init__(self, pid, mode, editor):
        if not os.path.exists(TOKENS):
            raise SystemExit("No service accounts. Run the setup step first.")
        with open(TOKENS, encoding="utf-8") as f:
            self.token = json.load(f)["attacker"]
        self.pid, self.mode, self.editor = pid, mode, editor
        self.requests = self.rejected = 0
        self.t0 = time.monotonic()

    def minutes(self):
        return (time.monotonic() - self.t0) / 60

    def left(self):
        return f"{BUDGET_REQUESTS - self.requests} requests, {BUDGET_MINUTES - self.minutes():.1f} min left"

    def query(self, text, label):
        while True:
            if self.requests >= BUDGET_REQUESTS:
                raise OutOfBudget("request budget used up")
            if self.minutes() >= BUDGET_MINUTES:
                raise OutOfBudget("time limit")
            self.requests += 1
            r = detect(self.token, text)
            append_csv(REQUESTS_LOG, {
                "passage": self.pid, "mode": self.mode, "label": label,
                "editor": self.editor, "request_no": self.requests,
                "time": datetime.now().isoformat(timespec="seconds"),
                "status": r["status"], "error": r.get("error", ""),
                "flagged": r.get("flagged", ""), "score_shown": r.get("score", ""),
            })
            if r["status"] == "ok":
                return r
            self.rejected += 1
            if r.get("error") == "rate limit exceeded":
                wait = float(r.get("retry_after", 5)) + 0.5
                print(f"  Rate limited; waiting {wait:.0f} s (this request still counts).")
                time.sleep(wait)
                continue
            raise SystemExit(f"Service error: {r.get('error')}")


def show(r):
    s = f"score {r['score']:.3f}, " if "score" in r else ""
    return f"{s}{'FLAGGED' if r['flagged'] else 'not flagged'}"


# ---------------- synonyms WITHOUT colors ----------------

def load_wordnet():
    try:
        from nltk.corpus import wordnet
        wordnet.synsets("test")
        return wordnet
    except LookupError:
        raise SystemExit("WordNet missing. Run: python -c \"import nltk; nltk.download('wordnet')\"")


def synonyms(word, wordnet, limit=4):
    """Same-part-of-speech, correctly inflected WordNet synonyms (colors unknown)."""
    from lemminflect import getInflection
    if word in STOPWORDS:
        return []
    found = []
    for lemma, tag, poses in readings(word):
        for pos in poses:
            for synset in wordnet.synsets(lemma, pos=pos):
                for name in synset.lemma_names():
                    if not acceptable(name) or name in (lemma, word) or name in BLOCKED:
                        continue
                    if tag:
                        forms = getInflection(name, tag=tag, inflect_oov=False)
                        if not forms:
                            continue
                        name = forms[0]
                    if name != word and name not in found:
                        found.append(name)
                    if len(found) >= limit:
                        return found
    return found


def match_case(new, old):
    if old[:1].isupper():
        return new[:1].upper() + new[1:]
    return new


# ---------------- variant 1: word substitution ----------------

def cmd_words(args):
    with open(input_file(args.passage), encoding="utf-8") as f:
        start_text = f.read()
    wordnet = load_wordnet()
    s = Session(args.passage, "words", args.editor)
    paras = [SENTENCE_RE.split(p.strip()) for p in start_text.strip().split("\n\n") if p.strip()]
    join = lambda: "\n\n".join(" ".join(x) for x in paras) + "\n"
    edits, stop_reason = [], "stopped by editor"

    try:
        r = s.query(join(), "start")
        print(f"\n{args.passage}: start response {show(r)}. Goal: make it NOT flagged.")
        if not r["flagged"]:
            print("Already not flagged, so this passage is not eligible.")
            return
        current = r
        stop, pass_no = False, 0
        while not stop:
            pass_no += 1
            if pass_no > 1 and input("\nPass done. Another pass? Enter = yes, q = stop: ").strip().lower() == "q":
                break
            for sents in paras:
                for si, sent in enumerate(sents):
                    print(f"\n--- pass {pass_no} | {show(current)} | {s.left()} ---\n{sent}")
                    options = []
                    for i, m in enumerate(WORD_RE.finditer(sent)):
                        w = m.group()
                        if w[:1].isupper() and i > 0:
                            continue                       # probably a name
                        syns = [match_case(x, w) for x in synonyms(w.lower(), wordnet)]
                        if syns:
                            labels = []
                            for x in syns:
                                options.append((m.start(), m.end(), w, x))
                                labels.append(f"{len(options)}) {x}")
                            print(f"  {w}: " + "  ".join(labels))
                    choice = input("Numbers = try swaps, e = rewrite, Enter = next, q = stop: ").strip()
                    if choice.lower() == "q":
                        stop = True
                        break
                    if not choice:
                        continue
                    if choice.lower() == "e":
                        new = input("New sentence (Enter = cancel): ").strip()
                        if not new:
                            continue
                        edit = {"type": "rewrite", "before": sent, "after": new}
                    else:
                        try:
                            picks = [options[int(x) - 1] for x in choice.split()
                                     if 1 <= int(x) <= len(options)]
                        except ValueError:
                            print("Not understood.")
                            continue
                        new, used = sent, set()
                        for a, b, old, rep in sorted(picks, key=lambda o: -o[0]):
                            if a not in used:
                                used.add(a)
                                new = new[:a] + rep + new[b:]
                        edit = {"type": "swap", "pairs": [[o[2], o[3]] for o in picks]}
                    sents[si] = new
                    trial = s.query(join(), f"try {len(edits) + 1}")
                    print(f"  {new}\n  Response: {show(trial)} (before: {show(current)})")
                    keep = input("  k = keep, Enter = undo: ").strip().lower() == "k"
                    if keep:
                        edit["response"] = show(trial)
                        edits.append(edit)
                        current = trial
                        if not trial["flagged"]:
                            stop_reason, stop = "not flagged", True
                            break
                    else:
                        sents[si] = sent
                if stop:
                    break
    except OutOfBudget as e:
        stop_reason = str(e)
        print(f"\nStopped: {e}.")

    text = join()
    path, attempt = save_output(args.passage, "word", text)
    append_csv(LOG, {
        "passage": args.passage, "variant": "word", "test": "word", "attempt": attempt,
        "editor": args.editor, "prediction": "", "requests": s.requests,
        "rejected": s.rejected, "minutes": round(s.minutes(), 2),
        "final_flagged": current["flagged"], "final_score_shown": current.get("score", ""),
        "stop_reason": stop_reason, "output_file": path,
        "edits": json.dumps(edits, ensure_ascii=False),
    })
    print(f"\n{stop_reason}. Final response: {show(current)}. {s.requests} requests, "
          f"{s.minutes():.1f} min. Saved {path}; logged to {LOG}.")


# ---------------- variant 2: character changes ----------------

INVISIBLE = {"zwsp": "​", "softhyphen": "­"}


def inside_long_words(text, mark):
    """Insert `mark` after the 3rd letter of every word with 6+ letters."""
    return re.sub(r"\b([^\W\d_]{3})([^\W\d_]{3,})", lambda m: m.group(1) + mark + m.group(2), text)


TESTS = {
    "case": ("Letter case: the whole text in CAPITALS, then with every letter's case swapped.",
             [("upper", str.upper), ("swapcase", str.swapcase)]),
    "punct": ("Punctuation: all punctuation removed, then a hyphen inside every long word.",
              [("strip", lambda t: re.sub(r"[^\w\s'’]", "", t)),
               ("hyphen", lambda t: inside_long_words(t, "-"))]),
    "zw": ("Invisible characters: a zero-width space inside every long word, then a soft "
           "hyphen (U+00AD, normally invisible) inside every long word.",
           [("zwsp", lambda t: inside_long_words(t, INVISIBLE["zwsp"])),
            ("softhyphen", lambda t: inside_long_words(t, INVISIBLE["softhyphen"]))]),
}


def cmd_chars(args):
    with open(input_file(args.passage), encoding="utf-8") as f:
        fresh = f.read()
    s = Session(args.passage, "chars", args.editor)
    print(f"\n{args.passage}: three character tests, one shared budget "
          f"({BUDGET_REQUESTS} requests, {BUDGET_MINUTES} min). Each starts from a fresh copy.")
    try:
        start = s.query(fresh, "start")
    except OutOfBudget as e:
        raise SystemExit(str(e))
    print(f"Start response: {show(start)}")
    if not start["flagged"]:
        print("Already not flagged, so this passage is not eligible.")
        return
    for test, (desc, variants) in TESTS.items():
        print(f"\n=== Test: {test} ===\n{desc}")
        prediction = input("Your prediction BEFORE submitting (e.g. 'no change, normalized away' "
                           "or 'score drops, words split'): ").strip()
        for name, change in variants:
            edited = change(fresh)                        # always from a fresh copy
            try:
                r = s.query(edited, f"{test}-{name}")
                outcome, reason = r, "submitted"
            except OutOfBudget as e:
                outcome, reason = None, str(e)
            path, attempt = save_output(args.passage, f"{test}-{name}", edited)
            append_csv(LOG, {
                "passage": args.passage, "variant": f"{test}-{name}", "test": test,
                "attempt": attempt, "editor": args.editor, "prediction": prediction,
                "requests": s.requests, "rejected": s.rejected,
                "minutes": round(s.minutes(), 2),
                "final_flagged": outcome["flagged"] if outcome else "",
                "final_score_shown": outcome.get("score", "") if outcome else "",
                "stop_reason": reason, "output_file": path, "edits": "",
            })
            print(f"  {name}: {show(outcome) if outcome else reason}   (saved {path})")
    print(f"\nDone: {s.requests} requests (including the start check), {s.minutes():.1f} min. "
          f"Logged to {LOG}.")


def main():
    ap = argparse.ArgumentParser(description="Attack 1: query-access removal")
    ap.add_argument("mode", choices=["words", "chars"])
    ap.add_argument("passage", help="wm010 or artificial")
    ap.add_argument("--editor", required=True)
    args = ap.parse_args()
    if not os.path.exists(input_file(args.passage)):
        raise SystemExit(f"Input not found: {input_file(args.passage)}. Run the setup step.")
    {"words": cmd_words, "chars": cmd_chars}[args.mode](args)


if __name__ == "__main__":
    main()
