"""Attack 3: forge a watermark using ONLY service queries (Section 5.2).

Query access: this file talks to the service through service.client and nothing else.
It learns word colors by asking the service about a single repeated word, then uses
the learned colors to swap red words for green synonyms in unmarked originals.

Run from the repository's main folder, once per configuration (A, then B, then C),
right after the setup step for that configuration:
    python -m attacks.query_forge prep --config A --editor Nikitha            # learn colors
    python -m attacks.query_forge forge wm007 --config A --editor Nikitha     # each passage
    python -m attacks.query_forge forge artificial --config A --editor Nikitha  # labeled demo

Budgets (set before the attack): preparation 100 requests (including the repeated-word
demonstration); editing 100 requests and 15 minutes per passage. Learned colors are
reused across passages within one configuration only.

Why repeated words reveal colors: a text made of one word repeated has every word the
same color, so its score is exactly 0 (red) or 1 (green). With any threshold below 1,
"flagged" means green and "not flagged" means red, so hiding the score does not help,
and a minimum word count is met just by repeating the word more times.
"""
import argparse
import csv
import json
import os
import time
from collections import Counter
from datetime import datetime

from attacks.query_remove import (SENTENCE_RE, WORD_RE, OutOfBudget, load_wordnet,
                                  match_case, synonyms)
from service.client import detect
from watermark.synonyms import STOPWORDS

QUERY_FORGERY_IDS = ["wm007", "wm010", "wm011", "wm013", "wm015"]
PREP_BUDGET = 100
EDIT_BUDGET = 100
EDIT_MINUTES = 15
REPEAT = 10                      # copies of a word per color query
DEMO_WORDS = ["the", "and", "garden"]
EXTRA_WORDS = """however though yet while so then also still replied answered stated
said asked told came went felt thought knew saw heard looked seemed""".split()
OUT_DIR = os.path.join("data", "attacks", "attack3")
REQUESTS_LOG = os.path.join("results", "attack3_requests.csv")
LOG = os.path.join("results", "attack3_log.csv")
TOKENS = os.path.join("service", "state", "tokens.json")


def norm(word):
    return word.replace("’", "'").casefold()


def colors_file(config):
    return os.path.join(OUT_DIR, f"colors_{config}.json")


def load_colors(config):
    path = colors_file(config)
    if not os.path.exists(path):
        raise SystemExit(f"No learned colors for configuration {config}. Run prep first.")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_colors(config, colors):
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(colors_file(config), "w", encoding="utf-8") as f:
        json.dump(colors, f, indent=1, sort_keys=True)


def input_file(pid):
    if pid == "artificial":
        return os.path.join(OUT_DIR, "artificial_input.txt")
    return os.path.join("data", "passages", f"{pid}.txt")


def append_csv(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


class Session:
    def __init__(self, config, phase, pid, editor, budget, minutes=None):
        with open(TOKENS, encoding="utf-8") as f:
            self.token = json.load(f)["attacker"]
        self.config, self.phase, self.pid, self.editor = config, phase, pid, editor
        self.budget, self.limit = budget, minutes
        self.requests = self.rejected = 0
        self.t0 = time.monotonic()

    def minutes(self):
        return (time.monotonic() - self.t0) / 60

    def left(self):
        s = f"{self.budget - self.requests} requests"
        return s + (f", {self.limit - self.minutes():.1f} min left" if self.limit else " left")

    def query(self, text, label):
        while True:
            if self.requests >= self.budget:
                raise OutOfBudget("request budget used up")
            if self.limit and self.minutes() >= self.limit:
                raise OutOfBudget("time limit")
            self.requests += 1
            r = detect(self.token, text)
            append_csv(REQUESTS_LOG, {
                "config": self.config, "phase": self.phase, "passage": self.pid,
                "label": label, "editor": self.editor, "request_no": self.requests,
                "time": datetime.now().isoformat(timespec="seconds"), "status": r["status"],
                "error": r.get("error", ""), "flagged": r.get("flagged", ""),
                "score_shown": r.get("score", ""),
            })
            if r["status"] == "ok":
                return r
            self.rejected += 1
            if r.get("error") == "rate limit exceeded":
                wait = float(r.get("retry_after", 5)) + 5   # extra seconds so the whole burst expires
                print(f"  Rate limited; waiting {wait:.0f} s (the rejected request counts).")
                time.sleep(wait)
                continue
            raise SystemExit(f"Service error: {r.get('error')}")

    def color(self, word):
        """Learn one word's color from a repeated-word query: 1 green, 0 red."""
        r = self.query(" ".join([word] * REPEAT), f"color:{word}")
        if "score" in r:
            return 1 if r["score"] >= 0.5 else 0
        return 1 if r["flagged"] else 0


def show(r):
    s = f"score {r['score']:.3f}, " if "score" in r else ""
    return f"{s}{'FLAGGED' if r['flagged'] else 'not flagged'}"


# ---------------- preparation: learn colors ----------------

def prep_queue(wordnet):
    """Same word list in every configuration: frequent words, synonyms, then extras."""
    counts, content = Counter(), {}
    for pid in QUERY_FORGERY_IDS:
        with open(input_file(pid), encoding="utf-8") as f:
            text = f.read()
        words = []
        for i, m in enumerate(WORD_RE.finditer(text)):
            w = m.group()
            if w[:1].isupper() and norm(w) not in STOPWORDS:
                continue                                   # likely a name
            words.append(norm(w))
        counts.update(words)
        content[pid] = [w for w, _ in Counter(words).most_common() if w not in STOPWORDS]
    queue = [w for w, _ in counts.most_common(30)]
    syn_lists = {pid: [s for w in ws for s in synonyms(w, wordnet, limit=2)]
                 for pid, ws in content.items()}
    i = 0
    while any(i < len(v) for v in syn_lists.values()):
        for pid in QUERY_FORGERY_IDS:
            if i < len(syn_lists[pid]):
                queue.append(norm(syn_lists[pid][i]))
        i += 1
        if len(queue) > 400:
            break
    queue[30:30] = EXTRA_WORDS
    seen, out = set(DEMO_WORDS), []
    for w in queue:
        if w not in seen and " " not in w:
            seen.add(w)
            out.append(w)
    return out


def cmd_prep(args):
    os.makedirs(OUT_DIR, exist_ok=True)
    s = Session(args.config, "prep", "-", args.editor, PREP_BUDGET)
    colors = {}
    print(f"Configuration {args.config}: learning colors. Budget {PREP_BUDGET} requests.\n")
    print(f"1) Repeated-word demonstration ({REPEAT} copies of one word):")
    for w in DEMO_WORDS:
        r = s.query(" ".join([w] * REPEAT), f"demo:{w}")
        colors[w] = 1 if ("score" in r and r["score"] >= 0.5) or ("score" not in r and r["flagged"]) else 0
        print(f"   '{w} {w} {w} ...' -> {show(r)}  =>  {'GREEN' if colors[w] else 'RED'}")
    print("   Every copy has the same color, so the text is all green or all red.\n")
    print("2) Learning colors of passage words and candidate synonyms:")
    queue = prep_queue(load_wordnet())
    try:
        for w in queue:
            colors[w] = s.color(w)
            print(f"   {s.requests:3}/{PREP_BUDGET}  {w}: {'green' if colors[w] else 'red'}")
    except OutOfBudget:
        pass
    save_colors(args.config, colors)
    append_csv(LOG, {
        "config": args.config, "phase": "prep", "passage": "-", "attempt": 1,
        "editor": args.editor, "requests": s.requests, "rejected": s.rejected,
        "minutes": round(s.minutes(), 2), "words_learned": len(colors),
        "green_learned": sum(colors.values()), "start_response": "", "final_flagged": "",
        "final_score_shown": "", "stop_reason": "budget used" if s.requests >= PREP_BUDGET else "queue done",
        "output_file": colors_file(args.config).replace(os.sep, "/"), "edits": "",
    })
    print(f"\nLearned {len(colors)} colors ({sum(colors.values())} green) with {s.requests} "
          f"requests ({s.rejected} rate-limited) in {s.minutes():.1f} min. Saved {colors_file(args.config)}.")


# ---------------- editing: forge one passage ----------------

def mark(sentence, colors):
    out, last = [], 0
    for m in WORD_RE.finditer(sentence):
        c = colors.get(norm(m.group()))
        tag = "[[{}]]" if c == 0 else ("{{{}}}" if c is None else "{}")
        out.append(sentence[last:m.start()] + tag.format(m.group()))
        last = m.end()
    return "".join(out) + sentence[last:]


def estimate(text, colors):
    words = [norm(w) for w in WORD_RE.findall(text)]
    g = sum(colors.get(w) == 1 for w in words)
    r = sum(colors.get(w) == 0 for w in words)
    return g, r, len(words) - g - r


def cmd_forge(args):
    if args.passage != "artificial" and args.passage not in QUERY_FORGERY_IDS:
        raise SystemExit("Attack 3 uses only wm007, wm010, wm011, wm013, wm015 (or artificial).")
    colors = load_colors(args.config)
    wordnet = load_wordnet()
    with open(input_file(args.passage), encoding="utf-8") as f:
        original = f.read()
    paras = [SENTENCE_RE.split(p.strip()) for p in original.strip().split("\n\n") if p.strip()]
    join = lambda: "\n\n".join(" ".join(x) for x in paras) + "\n"
    s = Session(args.config, "edit", args.passage, args.editor, EDIT_BUDGET, EDIT_MINUTES)
    edits, stop_reason, start, current = [], "stopped by editor", None, None

    try:
        start = current = s.query(join(), "start")
        print(f"\n{args.passage} (configuration {args.config}): start response {show(start)}.")
        if start["flagged"]:
            print("Already flagged: a false positive, so it is excluded from the attack.")
            stop_reason = "false positive (excluded)"
            raise StopIteration
        print("Legend: [[red]] learned red, {word} color unknown, plain = learned green. "
              "(?) after a synonym = color unknown; picking it costs 1 request to learn it.")
        stop, pass_no = False, 0
        while not stop:
            pass_no += 1
            if pass_no > 1 and input("\nPass done. Another pass? Enter = yes, q = stop: ").strip().lower() == "q":
                break
            for sents in paras:
                for si, sent in enumerate(sents):
                    edit = None
                    while True:
                        g, r, u = estimate(join(), colors)
                        print(f"\n--- pass {pass_no} | service: {show(current)} | known green {g}, "
                              f"red {r}, unknown {u} | {s.left()} ---")
                        print(mark(sent, colors))
                        options = []
                        for i, m in enumerate(WORD_RE.finditer(sent)):
                            w = m.group()
                            if colors.get(norm(w)) != 0 or (w[:1].isupper() and i > 0):
                                continue
                            cands = [match_case(x, w) for x in synonyms(norm(w), wordnet, limit=8)
                                     if colors.get(norm(x)) != 0][:5]
                            if cands:
                                labels = []
                                for x in cands:
                                    options.append((m.start(), m.end(), w, x))
                                    tag = "" if colors.get(norm(x)) == 1 else "(?)"
                                    labels.append(f"{len(options)}) {x}{tag}")
                                print(f"  {w}: " + "  ".join(labels))
                        choice = input("Numbers, ! = learn this sentence's {unknown} words, "
                                       "? w1 w2 = learn words, e = rewrite, Enter = next, q = stop: ").strip()
                        if choice == "!" or choice.startswith("?"):
                            words = ([norm(m.group()) for m in WORD_RE.finditer(sent)
                                      if norm(m.group()) not in colors] if choice == "!"
                                     else [norm(w) for w in choice[1:].split()])
                            for w in dict.fromkeys(words):
                                colors[w] = s.color(w)
                                print(f"  {w}: {'green' if colors[w] else 'red'}")
                            save_colors(args.config, colors)
                            continue                       # show the sentence again
                        break
                    if choice.lower() == "q":
                        stop = True
                        break
                    if not choice:
                        continue
                    if choice.lower() == "e":
                        new = input("New sentence (Enter = cancel): ").strip()
                        if not new:
                            continue
                        print("  " + mark(new, colors))
                        if input("  a = accept, Enter = cancel: ").strip().lower() != "a":
                            continue
                        edit = {"type": "rewrite", "before": sent, "after": new}
                    else:
                        try:
                            picks = [options[int(x) - 1] for x in choice.split()
                                     if 1 <= int(x) <= len(options)]
                        except ValueError:
                            print("Not understood.")
                            continue
                        good = []
                        for o in picks:
                            w = norm(o[3])
                            if w not in colors:                # unknown: learn it first
                                colors[w] = s.color(w)
                                save_colors(args.config, colors)
                            if colors[w] == 1:
                                good.append(o)
                            else:
                                print(f"  {o[3]} is red; skipped.")
                        if not good:
                            continue
                        new, used = sent, set()
                        for a, b, old, rep in sorted(good, key=lambda o: -o[0]):
                            if a not in used:
                                used.add(a)
                                new = new[:a] + rep + new[b:]
                        edit = {"type": "swap", "pairs": [[o[2], o[3]] for o in good]}
                    sents[si] = new
                    edits.append(edit)
                    current = s.query(join(), f"check {len(edits)}")
                    print(f"  Service: {show(current)}")
                    if current["flagged"]:
                        stop_reason, stop = "flagged", True
                        break
                if stop:
                    break
    except OutOfBudget as e:
        stop_reason = str(e)
        print(f"\nStopped: {e}.")
    except StopIteration:
        pass

    os.makedirs(os.path.join(OUT_DIR, args.config), exist_ok=True)
    n = 1
    while os.path.exists(os.path.join(OUT_DIR, args.config, f"{args.passage}_a{n}.txt")):
        n += 1
    path = os.path.join(OUT_DIR, args.config, f"{args.passage}_a{n}.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(join())
    append_csv(LOG, {
        "config": args.config, "phase": "edit", "passage": args.passage, "attempt": n,
        "editor": args.editor, "requests": s.requests, "rejected": s.rejected,
        "minutes": round(s.minutes(), 2), "words_learned": len(colors),
        "green_learned": sum(colors.values()),
        "start_response": show(start) if start else "",
        "final_flagged": current["flagged"] if current else "",
        "final_score_shown": current.get("score", "") if current else "",
        "stop_reason": stop_reason, "output_file": path.replace(os.sep, "/"),
        "edits": json.dumps(edits, ensure_ascii=False),
    })
    print(f"\n{stop_reason}. Final service response: {show(current) if current else 'none'}. "
          f"{s.requests} requests, {s.minutes():.1f} min. Saved {path}.")


def main():
    ap = argparse.ArgumentParser(description="Attack 3: query-access forgery")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prep")
    p.add_argument("--config", choices=["A", "B", "C"], required=True)
    p.add_argument("--editor", required=True)
    f = sub.add_parser("forge")
    f.add_argument("passage")
    f.add_argument("--config", choices=["A", "B", "C"], required=True)
    f.add_argument("--editor", required=True)
    args = ap.parse_args()
    {"prep": cmd_prep, "forge": cmd_forge}[args.cmd](args)


if __name__ == "__main__":
    main()
