"""Interactive watermarking tool: replace red words with green synonyms.

Run from the repository's main folder:
    python -m watermark.embed wm001 --editor Sravya --target 0.75 --minutes 15

Works one sentence at a time. Red words are shown as [[word]], with numbered green
synonyms (already in the right form, e.g. "hesitated" for "paused"). At each sentence:
    1 3     apply suggestions 1 and 3
    e       rewrite the sentence yourself; you see its new score before accepting
    Enter   keep the sentence and move on
    q       stop
It stops at the target score or the time limit, whichever comes first, and always saves
the BEST version. Every attempt (including failures) is saved and logged.

Evaluation passages (wm006-wm015) must use the frozen settings in config.json.
"""
import argparse
import csv
import json
import os
import re
import time

from detector.scoring import WORD_RE, load_key, normalize_text, score, tokenize, word_color
from watermark.changes import changed_words
from watermark.synonyms import green_synonyms

LOG = os.path.join("results", "watermark_log.csv")
# Split after . ! ? (or a closing quote), but not after titles such as "Mrs." or "Dr.".
SENTENCE_RE = re.compile(
    r"(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bSt\.)(?<!\bMessrs\.)"
    r"(?<=[.!?\"'”])\s+(?=[A-Z\"'“])"
)
ARTICLE_RE = re.compile(r"\b([Aa])(n?)(\s+)$")


# ---------- helpers ----------

def load_wordnet():
    try:
        from nltk.corpus import wordnet
        wordnet.synsets("test")
        return wordnet
    except LookupError:
        raise SystemExit("WordNet missing. Run: python -c \"import nltk; nltk.download('wordnet')\"")
    except ImportError:
        raise SystemExit("nltk missing. Run: python -m pip install -r requirements.txt")


def match_case(new, old):
    if old.isupper() and len(old) > 1:
        return new.upper()
    if old[:1].isupper():
        return new[:1].upper() + new[1:]
    return new


def split_passage(text):
    """List of paragraphs, each a list of sentences."""
    return [SENTENCE_RE.split(p.strip()) for p in text.strip().split("\n\n") if p.strip()]


def join_passage(paras):
    return "\n\n".join(" ".join(sents) for sents in paras) + "\n"


def red_words(sentence, key):
    """(start, end, original, normalized, is_first_word) for each red word in the sentence."""
    out = []
    for i, m in enumerate(WORD_RE.finditer(normalize_text(sentence))):
        if word_color(m.group(), key) == 0:
            out.append((m.start(), m.end(), sentence[m.start():m.end()], m.group(), i == 0))
    return out


def mark_red(sentence, key):
    shown = sentence
    for start, end, orig, _, _ in reversed(red_words(sentence, key)):
        shown = shown[:start] + f"[[{orig}]]" + shown[end:]
    return shown


def replace_word(text, start, end, new):
    """Replace text[start:end] with `new`, fixing a preceding "a"/"an" if needed."""
    before = text[:start]
    m = ARTICLE_RE.search(before)
    if m:
        article = "an" if new[:1].lower() in "aeiou" else "a"
        if m.group(1).isupper():
            article = article.capitalize()
        before = before[:m.start()] + article + m.group(3)
    return before + new + text[end:]


def next_attempt(out_dir, pid):
    n = 1
    while os.path.exists(os.path.join(out_dir, f"{pid}_a{n}.txt")):
        n += 1
    return n


# ---------- main loop ----------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("passage", help="e.g. wm001")
    ap.add_argument("--editor", required=True, help="your name (for the blind quality check)")
    ap.add_argument("--target", type=float, default=0.75)
    ap.add_argument("--minutes", type=float, default=15)
    args = ap.parse_args()

    with open(os.path.join("data", "metadata.csv"), encoding="utf-8") as f:
        meta = {r["id"]: r for r in csv.DictReader(f)}
    if args.passage not in meta or meta[args.passage]["collection"] != "watermark":
        raise SystemExit(f"{args.passage} is not a watermark passage.")
    set_name = meta[args.passage]["set"]

    # Evaluation passages must use frozen settings.
    if set_name == "evaluation":
        if not os.path.exists("config.json"):
            raise SystemExit("config.json not found. Freeze settings before evaluation.")
        with open("config.json", encoding="utf-8") as f:
            cfg = json.load(f)
        args.target, args.minutes = cfg["target"], cfg["minutes"]
        print(f"Using frozen settings: target {args.target}, {args.minutes} minutes.")

    key = load_key("key.bin")
    wordnet = load_wordnet()

    with open(os.path.join("data", "passages", f"{args.passage}.txt"), encoding="utf-8") as f:
        original = f.read()
    paras = split_passage(original)
    start_score = score(original, key, args.target)["green_fraction"]
    best_text, best_score = original, start_score
    edits = []
    stop_reason = "finished all sentences"
    t0 = time.monotonic()

    def current():
        text = join_passage(paras)
        return text, score(text, key, args.target)["green_fraction"]

    print(f"\n{args.passage} ({set_name}) start score {start_score:.3f}, target {args.target}")
    total_sents = sum(len(s) for s in paras)
    done, stop = 0, False
    for sents in paras:
        for si, sent in enumerate(sents):
            done += 1
            text, now = current()
            elapsed = (time.monotonic() - t0) / 60
            if now >= args.target:
                stop_reason, stop = "reached target", True
                break
            if elapsed >= args.minutes:
                stop_reason, stop = "time limit", True
                break

            print(f"\n--- Sentence {done}/{total_sents} | score {now:.3f} | "
                  f"{args.minutes - elapsed:.1f} min left ---")
            print(mark_red(sent, key))
            options = []
            for start, end, orig, norm, first in red_words(sent, key):
                if orig[:1].isupper() and not first:
                    continue                         # capitalized mid-sentence: a name
                syns = [match_case(s, orig) for s in green_synonyms(norm, key, wordnet)]
                if syns:
                    labels = []
                    for s in syns:
                        options.append((start, end, orig, s))
                        labels.append(f"{len(options)}) {s}")
                    print(f"  {orig}: " + "  ".join(labels))
            choice = input("Numbers to apply, e = rewrite, Enter = keep, q = stop: ").strip()
            n_before = len(edits)

            if choice.lower() == "q":
                stop_reason, stop = "stopped by editor", True
                break
            if choice.lower() == "e":
                draft = sent
                while True:
                    new = input("New sentence (Enter = cancel): ").strip()
                    if not new:
                        break
                    if not tokenize(new):
                        print("That has no words; try again.")
                        continue
                    sents[si] = new
                    _, preview = current()
                    sents[si] = draft
                    print(f"  {mark_red(new, key)}")
                    print(f"  Score would be {preview:.3f} (now {now:.3f}).")
                    ok = input("  a = accept, e = edit again, Enter = cancel: ").strip().lower()
                    if ok == "a":
                        edits.append({"type": "rewrite", "before": sent, "after": new})
                        sents[si] = new
                        break
                    if ok != "e":
                        break
            elif choice:
                try:
                    picks = sorted({int(x) for x in choice.split()})
                    chosen = [options[p - 1] for p in picks if 1 <= p <= len(options)]
                except ValueError:
                    print("Not understood; sentence kept.")
                    chosen = []
                used, new = set(), sent
                for start, end, orig, rep in sorted(chosen, key=lambda o: -o[0]):
                    if start in used:                # two choices for the same word: keep one
                        continue
                    used.add(start)
                    new = replace_word(new, start, end, rep)
                    edits.append({"type": "swap", "from": orig, "to": rep})
                sents[si] = new

            text, now = current()
            for e in edits[n_before:]:
                e["score_after"] = round(now, 4)    # shows whether each edit helped
            if now > best_score:
                best_text, best_score = text, now
        if stop:
            break

    text, now = current()
    if now > best_score:
        best_text, best_score = text, now
    minutes = (time.monotonic() - t0) / 60

    out_dir = os.path.join("data", "watermark", set_name)
    os.makedirs(out_dir, exist_ok=True)
    attempt = next_attempt(out_dir, args.passage)
    out_path = os.path.join(out_dir, f"{args.passage}_a{attempt}.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(best_text)

    final = score(best_text, key, args.target)
    row = {
        "passage": args.passage, "set": set_name, "attempt": attempt, "editor": args.editor,
        "target": args.target, "minute_limit": args.minutes,
        "start_score": round(start_score, 4), "final_score": round(final["green_fraction"], 4),
        "reached_target": final["green_fraction"] >= args.target,
        "minutes_spent": round(minutes, 2), "stop_reason": stop_reason,
        "changed_words": changed_words(original, best_text),
        "total_words": final["total_words"], "distinct_words": final["distinct_words"],
        "output_file": out_path.replace(os.sep, "/"),
        "edits": json.dumps(edits, ensure_ascii=False),
    }
    os.makedirs("results", exist_ok=True)
    new_log = not os.path.exists(LOG)
    with open(LOG, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new_log:
            w.writeheader()
        w.writerow(row)

    print(f"\nStopped: {stop_reason}. Score {start_score:.3f} -> {final['green_fraction']:.3f} "
          f"({row['changed_words']} words changed, {minutes:.1f} min).")
    print(f"Saved {out_path} and logged to {LOG}")


if __name__ == "__main__":
    main()
