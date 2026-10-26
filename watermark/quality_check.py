"""Blind quality check: compare an original passage with its edited version.

Run from the repository's main folder:
    python -m watermark.quality_check wm004 --reviewer Nikitha
    python -m watermark.quality_check wm004 --reviewer Nikitha --attempt 2

Shows the original and the edited text WITHOUT any scores, detector decisions, or whether
the target was reached. The reviewer answers two questions:
    1. Is the main meaning preserved?
    2. Is the prose readable?
Both must be "yes" for the output to be usable. Answers are saved to
results/quality_checks.csv. The reviewer must not be the person who edited the passage.
"""
import argparse
import csv
import difflib
import os
from datetime import datetime

from detector.scoring import tokenize

LOG = os.path.join("results", "watermark_log.csv")
OUT = os.path.join("results", "quality_checks.csv")
FIELDS = ["passage", "set", "attempt", "editor", "reviewer", "meaning_preserved",
          "readable", "usable", "notes", "reviewed_at"]


def ask_yes_no(question):
    while True:
        a = input(f"{question} (y/n): ").strip().lower()
        if a in ("y", "yes"):
            return True
        if a in ("n", "no"):
            return False
        print("Please type y or n.")


def word_changes(before, after):
    """List of 'old -> new' word changes (no scores)."""
    a, b = tokenize(before), tokenize(after)
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes():
        if tag != "equal":
            out.append(f"{' '.join(a[i1:i2]) or '(nothing)'}  ->  {' '.join(b[j1:j2]) or '(deleted)'}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("passage", help="e.g. wm004")
    ap.add_argument("--reviewer", required=True, help="your name")
    ap.add_argument("--attempt", type=int, help="attempt number (default: latest)")
    args = ap.parse_args()

    with open(LOG, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["passage"] == args.passage]
    if not rows:
        raise SystemExit(f"No watermarking attempts found for {args.passage}.")
    if args.attempt:
        rows = [r for r in rows if int(r["attempt"]) == args.attempt]
        if not rows:
            raise SystemExit(f"{args.passage} has no attempt {args.attempt}.")
    row = max(rows, key=lambda r: int(r["attempt"]))

    if row["editor"].strip().lower() == args.reviewer.strip().lower():
        raise SystemExit("You edited this passage, so you cannot review it. Ask a teammate.")

    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if (r["passage"], r["attempt"], r["reviewer"].lower()) == \
                        (args.passage, row["attempt"], args.reviewer.lower()):
                    raise SystemExit("You already reviewed this attempt.")

    with open(os.path.join("data", "passages", f"{args.passage}.txt"), encoding="utf-8") as f:
        original = f.read().strip()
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
    notes = input("Notes (optional, e.g. which change sounds odd): ").strip()

    new_file = not os.path.exists(OUT)
    with open(OUT, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        w.writerow({
            "passage": args.passage, "set": row["set"], "attempt": row["attempt"],
            "editor": row["editor"], "reviewer": args.reviewer,
            "meaning_preserved": meaning, "readable": readable,
            "usable": meaning and readable, "notes": notes,
            "reviewed_at": datetime.now().isoformat(timespec="seconds"),
        })
    print(f"\nSaved to {OUT}. Usable: {'yes' if meaning and readable else 'no'}.")


if __name__ == "__main__":
    main()
