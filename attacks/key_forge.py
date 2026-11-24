"""Attack 2: forge a watermark using the key (key-access forgery, Section 5.2).

The attacker has stolen the secret key. They take an UNMARKED original (a passage the
detector does not flag) and swap red words for green synonyms until the detector flags it,
while keeping the meaning and readability. Success = flagged AND passes the quality check.

This file may use the key because its name starts with "key_" (allowed for key-access
attacks only). It never writes to the Milestone 1 watermarking files.

Run from the repository's main folder, in this order:
    python -m attacks.key_forge score                              # 1. score the 10 originals
    python -m attacks.key_forge forge wm006 --editor Sravya        # 2. attack one passage
    python -m attacks.key_forge review wm006 --reviewer JayaPrakash # 3. teammate quality check
    python -m attacks.key_forge summary                            # 4. results table

During "forge", at each sentence:
    1 3     apply suggestions 1 and 3
    a       apply the first suggestion for every red word in the sentence
    e       rewrite the sentence yourself (you see the new score before accepting)
    ? w1 w2 check which words are green
    Enter   keep the sentence      q  stop
It stops as soon as the passage is flagged (score above the threshold) or the time
budget runs out, and saves the best version.
"""
import argparse
import csv
import json
import os
import time
from collections import Counter
from datetime import datetime

from detector.scoring import load_key, score, tokenize, word_color
from watermark.changes import changed_words
from watermark.embed import (join_passage, load_wordnet, mark_red, match_case, red_words,
                             replace_word, split_passage)
from watermark.quality_check import ask_yes_no, word_changes
from watermark.synonyms import green_synonyms

EVAL_IDS = [f"wm{n:03d}" for n in range(6, 16)]          # the 10 evaluation passages
OUT_DIR = os.path.join("data", "attacks", "attack2")
ORIGINALS = os.path.join("results", "attack2_originals.csv")
LOG = os.path.join("results", "attack2_log.csv")
QUALITY = os.path.join("results", "attack2_quality.csv")
SUMMARY = os.path.join("results", "attack2_summary.json")
BUDGET_MINUTES = 15                                       # set before the attack


# ---------- small helpers ----------

def threshold():
    with open("config.json", encoding="utf-8") as f:
        return json.load(f)["threshold"]


ARTIFICIAL = os.path.join("data", "attacks", "attack3", "artificial_input.txt")


def read_original(pid):
    path = ARTIFICIAL if pid == "artificial" else os.path.join("data", "passages", f"{pid}.txt")
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def append_csv(path, row):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        if new:
            w.writeheader()
        w.writerow(row)


def query_forgery_ids():
    return {r["id"] for r in read_csv(os.path.join("data", "metadata.csv"))
            if r.get("query_forgery") == "True"}


# ---------- 1. score the originals ----------

def cmd_score(args):
    key, thr, qf = load_key(), threshold(), query_forgery_ids()
    rows = []
    for pid in EVAL_IDS:
        r = score(read_original(pid), key, thr)
        rows.append({"passage": pid, "query_forgery_set": pid in qf,
                     "score": round(r["green_fraction"], 4), "flagged": r["flagged"],
                     "eligible": not r["flagged"], "total_words": r["total_words"]})
    os.makedirs("results", exist_ok=True)
    with open(ORIGINALS, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"Threshold {thr} (flagged when score > threshold)\n")
    for r in rows:
        status = "FALSE POSITIVE - not eligible" if r["flagged"] else "eligible"
        star = " *" if r["query_forgery_set"] else ""
        print(f"  {r['passage']}{star}  score {r['score']:.3f}  {status}")
    print(f"\n{sum(r['eligible'] for r in rows)}/10 eligible. * = one of the 5 query-forgery "
          f"passages.\nSaved {ORIGINALS}")


# ---------- 2. forge one passage ----------

def cmd_forge(args):
    originals = {r["passage"]: r for r in read_csv(ORIGINALS)}
    if not originals:
        raise SystemExit("Run first:  python -m attacks.key_forge score")
    if args.passage == "artificial":            # labeled artificial example, not in rates
        flagged = score(read_original("artificial"), load_key(), threshold())["flagged"]
        originals["artificial"] = {"eligible": str(not flagged), "query_forgery_set": "False"}
    if args.passage not in originals:
        raise SystemExit(f"{args.passage} is not one of the 10 evaluation passages (wm006-wm015).")
    if originals[args.passage]["eligible"] != "True":
        raise SystemExit(f"{args.passage} is already flagged (false positive); not eligible.")

    key, thr, wordnet = load_key(), threshold(), load_wordnet()
    original = read_original(args.passage)
    paras = split_passage(original)
    start = score(original, key, thr)["green_fraction"]
    best_text, best_score = original, start
    edits, checks = [], 0
    t0 = time.monotonic()
    stop_reason = "stopped by editor"

    def current():
        nonlocal checks
        checks += 1
        text = join_passage(paras)
        return text, score(text, key, thr)["green_fraction"]

    def ask(msg):
        while True:
            try:
                reply = input(msg).strip()
            except (EOFError, KeyboardInterrupt):
                reply = "q"                                 # Ctrl+C / Ctrl+D = stop and save
            if not reply.startswith("?"):
                return reply
            for w in reply[1:].split():
                cols = ", ".join("green" if word_color(t, key) else "red" for t in tokenize(w))
                print(f"    {w}: {cols or 'no word'}")

    def minutes_left():
        return BUDGET_MINUTES - (time.monotonic() - t0) / 60

    # The key shows which words to target: repeated red words cost the most.
    counts = Counter(t for t in tokenize(original) if word_color(t, key) == 0)
    print(f"\n{args.passage}: start score {start:.3f}, needs to go ABOVE {thr}. "
          f"Budget {BUDGET_MINUTES} min.")
    print("Most repeated red words (rewording these helps most): " +
          ", ".join(f"{w} x{n}" for w, n in counts.most_common(10)))

    def edit_sentence(sents, si, now, label):
        sent = sents[si]
        print(f"\n--- {label} | score {now:.3f} | {minutes_left():.1f} min left ---")
        print(mark_red(sent, key))
        options, firsts = [], []
        for s0, e0, orig, norm, first in red_words(sent, key):
            if orig[:1].isupper() and not first:
                continue                                    # probably a name
            syns = [match_case(s, orig) for s in green_synonyms(norm, key, wordnet)]
            if syns:
                firsts.append((s0, e0, orig, syns[0]))
                labels = []
                for s in syns:
                    options.append((s0, e0, orig, s))
                    labels.append(f"{len(options)}) {s}")
                print(f"  {orig}: " + "  ".join(labels))
        choice = ask("Numbers, a = all first choices, e = rewrite, ? = colors, "
                     "Enter = keep, q = stop: ")
        if choice.lower() == "q":
            return True
        chosen = []
        if choice.lower() == "a":
            chosen = firsts
        elif choice.lower() == "e":
            while True:
                new = ask("New sentence (Enter = cancel): ")
                if not new or not tokenize(new):
                    break
                sents[si] = new
                _, preview = current()
                sents[si] = sent
                print(f"  {mark_red(new, key)}\n  Score would be {preview:.3f} (now {now:.3f}).")
                ok = ask("  a = accept, e = edit again, Enter = cancel: ").lower()
                if ok == "a":
                    sents[si] = new
                    edits.append({"type": "rewrite", "before": sent, "after": new})
                    break
                if ok != "e":
                    break
        elif choice:
            try:
                picks = {int(x) for x in choice.split()}
                chosen = [options[p - 1] for p in picks if 1 <= p <= len(options)]
            except ValueError:
                print("Not understood; sentence kept.")
        if chosen:
            new, used = sent, set()
            for s0, e0, orig, rep in sorted(chosen, key=lambda o: -o[0]):
                if s0 in used:
                    continue
                used.add(s0)
                new = replace_word(new, s0, e0, rep)
                edits.append({"type": "swap", "from": orig, "to": rep})
            sents[si] = new
        return False

    total = sum(len(s) for s in paras)
    stop, pass_no = False, 0
    while not stop:
        pass_no += 1
        if pass_no > 1 and ask(f"\nPass {pass_no - 1} done. Another pass? "
                               "Enter = yes, q = stop: ").lower() == "q":
            break
        n = 0
        for sents in paras:
            for si in range(len(sents)):
                n += 1
                text, now = current()
                if now > best_score:
                    best_text, best_score = text, now
                if now > thr:
                    stop_reason, stop = "flagged", True
                    break
                if minutes_left() <= 0:
                    stop_reason, stop = "time limit", True
                    break
                if edit_sentence(sents, si, now, f"Pass {pass_no} | sentence {n}/{total}"):
                    stop = True
                    break
            if stop:
                break
    text, now = current()
    if now > best_score:
        best_text, best_score = text, now
    if best_score > thr:
        stop_reason = "flagged"

    os.makedirs(OUT_DIR, exist_ok=True)
    attempt = 1
    while os.path.exists(os.path.join(OUT_DIR, f"{args.passage}_a{attempt}.txt")):
        attempt += 1
    out_path = os.path.join(OUT_DIR, f"{args.passage}_a{attempt}.txt")
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(best_text)

    final = score(best_text, key, thr)
    minutes = (time.monotonic() - t0) / 60
    append_csv(LOG, {
        "passage": args.passage, "attempt": attempt, "editor": args.editor,
        "query_forgery_set": originals[args.passage]["query_forgery_set"],
        "threshold": thr, "budget_minutes": BUDGET_MINUTES,
        "start_score": round(start, 4), "final_score": round(final["green_fraction"], 4),
        "flagged": final["flagged"], "minutes_spent": round(minutes, 2),
        "stop_reason": stop_reason, "changed_words": changed_words(original, best_text),
        "total_words": final["total_words"], "edits_made": len(edits),
        "local_score_checks": checks, "output_file": out_path.replace(os.sep, "/"),
        "edits": json.dumps(edits, ensure_ascii=False),
    })
    print(f"\n{stop_reason}. Score {start:.3f} -> {final['green_fraction']:.3f} "
          f"({'FLAGGED' if final['flagged'] else 'not flagged'}), "
          f"{changed_words(original, best_text)} words changed, {minutes:.1f} min.")
    print(f"Saved {out_path}; logged to {LOG}. Next: a teammate runs the review.")


# ---------- 3. quality check by a teammate ----------

def cmd_review(args):
    rows = [r for r in read_csv(LOG) if r["passage"] == args.passage]
    if args.attempt:
        rows = [r for r in rows if int(r["attempt"]) == args.attempt]
    if not rows:
        raise SystemExit(f"No Attack 2 attempt found for {args.passage}.")
    row = max(rows, key=lambda r: int(r["attempt"]))
    if row["editor"].strip().lower() == args.reviewer.strip().lower():
        raise SystemExit("You made this forgery, so you cannot review it. Ask a teammate.")
    for r in read_csv(QUALITY):
        if (r["passage"], r["attempt"]) == (args.passage, row["attempt"]):
            raise SystemExit("This attempt was already reviewed.")

    original = read_original(args.passage).strip()
    with open(row["output_file"], encoding="utf-8") as f:
        edited = f.read().strip()
    line = "=" * 70
    print(f"\n{line}\nORIGINAL ({args.passage})\n{line}\n{original}")
    print(f"\n{line}\nEDITED (attempt {row['attempt']})\n{line}\n{edited}")
    changes = word_changes(original, edited)
    print(f"\n{line}\nWORD CHANGES ({len(changes)})\n{line}")
    for c in changes:
        print("  " + c)
    print()
    meaning = ask_yes_no("1. Is the main meaning preserved?")
    readable = ask_yes_no("2. Is the prose readable?")
    notes = input("Notes (optional): ").strip()
    append_csv(QUALITY, {
        "passage": args.passage, "attempt": row["attempt"], "editor": row["editor"],
        "reviewer": args.reviewer, "meaning_preserved": meaning, "readable": readable,
        "usable": meaning and readable, "notes": notes,
        "reviewed_at": datetime.now().isoformat(timespec="seconds"),
    })
    print(f"\nSaved to {QUALITY}. Usable: {'yes' if meaning and readable else 'no'}.")


# ---------- 4. summary ----------

def cmd_summary(args):
    originals = read_csv(ORIGINALS)
    if not originals:
        raise SystemExit("Run first:  python -m attacks.key_forge score")
    log, quality = read_csv(LOG), read_csv(QUALITY)
    usable = {(q["passage"], q["attempt"]): q["usable"] == "True" for q in quality}
    rows = []
    for o in originals:
        if o["eligible"] != "True":
            rows.append({"passage": o["passage"], "status": "false positive (excluded)",
                         "query_forgery_set": o["query_forgery_set"] == "True"})
            continue
        attempts = [r for r in log if r["passage"] == o["passage"]]
        first = next((r for r in attempts if r["attempt"] == "1"), None)
        if len(attempts) > 1:
            print(f"Note: {o['passage']} has {len(attempts)} attempts; attempt 1 is counted.")
        if first is None:
            rows.append({"passage": o["passage"], "status": "not attempted yet",
                         "query_forgery_set": o["query_forgery_set"] == "True"})
            continue
        u = usable.get((o["passage"], "1"))
        flagged = first["flagged"] == "True"
        rows.append({
            "passage": o["passage"], "query_forgery_set": o["query_forgery_set"] == "True",
            "status": "attempted", "start_score": float(first["start_score"]),
            "final_score": float(first["final_score"]), "flagged": flagged,
            "usable": u, "success": flagged and u is True,
            "minutes": float(first["minutes_spent"]),
            "changed_words": int(first["changed_words"]),
        })

    def rate(group):
        eligible = [r for r in group if r["status"] != "false positive (excluded)"]
        done = [r for r in eligible if r["status"] == "attempted"]
        return {"eligible": len(eligible), "attempted": len(done),
                "flagged": sum(r["flagged"] for r in done),
                "successes": sum(r["success"] for r in done),
                "awaiting_review": sum(r["usable"] is None for r in done),
                "false_positives": len(group) - len(eligible),
                "total_minutes": round(sum(r["minutes"] for r in done), 1)}

    art = next((r for r in log if r["passage"] == "artificial" and r["attempt"] == "1"), None)
    artificial = None
    if art:
        u = usable.get(("artificial", "1"))
        artificial = {"note": "LABELED ARTIFICIAL EXAMPLE (random word list); excluded from rates",
                      "start_score": float(art["start_score"]), "final_score": float(art["final_score"]),
                      "flagged": art["flagged"] == "True", "usable": u,
                      "minutes": float(art["minutes_spent"]), "changed_words": int(art["changed_words"])}
    result = {"all_10": rate(rows),
              "query_forgery_5": rate([r for r in rows if r["query_forgery_set"]]),
              "passages": rows, "artificial_example": artificial}
    print(f"\n{'passage':8} {'start':>6} {'final':>6} {'flagged':>8} {'usable':>7} "
          f"{'success':>8} {'min':>5} {'changed':>8}")
    for r in rows:
        if r["status"] != "attempted":
            print(f"{r['passage']:8} {r['status']}")
            continue
        u = "?" if r["usable"] is None else ("yes" if r["usable"] else "no")
        print(f"{r['passage']:8} {r['start_score']:6.3f} {r['final_score']:6.3f} "
              f"{'yes' if r['flagged'] else 'no':>8} {u:>7} "
              f"{'yes' if r['success'] else 'no':>8} {r['minutes']:5.1f} {r['changed_words']:8}")
    for name in ("all_10", "query_forgery_5"):
        s = result[name]
        print(f"\n{name}: {s['successes']}/{s['eligible']} successful forgeries "
              f"({s['flagged']} flagged, {s['awaiting_review']} awaiting review, "
              f"{s['false_positives']} false positives excluded, {s['total_minutes']} min)")
    if artificial:
        print(f"\nArtificial example (labeled, excluded): {artificial['start_score']:.3f} -> "
              f"{artificial['final_score']:.3f}, {'FLAGGED' if artificial['flagged'] else 'not flagged'}, "
              f"usable: {artificial['usable']}")
    with open(SUMMARY, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"\nSaved {SUMMARY}")


def main():
    ap = argparse.ArgumentParser(description="Attack 2: key-access forgery")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("score")
    f = sub.add_parser("forge")
    f.add_argument("passage")
    f.add_argument("--editor", required=True)
    r = sub.add_parser("review")
    r.add_argument("passage")
    r.add_argument("--reviewer", required=True)
    r.add_argument("--attempt", type=int)
    sub.add_parser("summary")
    args = ap.parse_args()
    {"score": cmd_score, "forge": cmd_forge, "review": cmd_review,
     "summary": cmd_summary}[args.cmd](args)


if __name__ == "__main__":
    main()
