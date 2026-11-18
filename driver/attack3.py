"""Experiment driver for Attack 3 (query-access forgery). Uses the key: NOT attack code.

    python -m driver.attack3 setup --config A                  # before each configuration
    python -m driver.attack3 review wm007 --config A --reviewer Sravya
    python -m driver.attack3 summary                           # all configurations

setup:   resets the service to configuration A, B or C (counters, logs, accounts),
         clears the attacker's learned colors for that configuration, records the true
         scores of the 5 selected originals (eligible = not flagged), and writes the
         labeled artificial example.
review:  blind quality check of a forged passage against its original.
summary: per configuration: what the attacker learned, preparation and editing requests
         and time, successes; and a comparison with Attack 2 (key access) on the same passages.
"""
import argparse
import csv
import json
import os
from datetime import datetime

from detector.scoring import load_key, score, word_color
from driver.attack1 import VOCAB
from driver.experiment import setup as reset_service
from watermark.changes import changed_words
from watermark.quality_check import ask_yes_no, word_changes

IDS = ["wm007", "wm010", "wm011", "wm013", "wm015"]
OUT_DIR = os.path.join("data", "attacks", "attack3")
START = os.path.join("results", "attack3_start.json")
LOG = os.path.join("results", "attack3_log.csv")
QUALITY = os.path.join("results", "attack3_quality.csv")
SUMMARY = os.path.join("results", "attack3_summary.json")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def threshold():
    return json.load(open("config.json", encoding="utf-8"))["threshold"]


def original_path(pid):
    if pid == "artificial":
        return os.path.join(OUT_DIR, "artificial_input.txt")
    return os.path.join("data", "passages", f"{pid}.txt")


def cmd_setup(args):
    reset_service(args.config)                       # real clock: rate limits cost real time
    colors = os.path.join(OUT_DIR, f"colors_{args.config}.json")
    if os.path.exists(colors):
        os.remove(colors)                            # attacker starts with no learned colors
    key, thr = load_key(), threshold()
    os.makedirs(OUT_DIR, exist_ok=True)
    art = os.path.join(OUT_DIR, "artificial_input.txt")
    if not os.path.exists(art):                      # same artificial text in all configs
        reds = [w for w in VOCAB if word_color(w, key) == 0][:24]
        greens = [w for w in VOCAB if word_color(w, key) == 1][:6]
        words = []
        for i in range(6):
            words += reds[i * 4:i * 4 + 4] + greens[i:i + 1]
        sents = [" ".join(words[i:i + 5]).capitalize() + "." for i in range(0, 30, 5)]
        with open(art, "w", encoding="utf-8") as f:
            f.write(" ".join(sents) + "\n")
    start = json.load(open(START, encoding="utf-8")) if os.path.exists(START) else {}
    start[args.config] = {}
    print(f"Service reset to configuration {args.config}; learned colors cleared.\n")
    for pid in IDS + ["artificial"]:
        r = score(read(original_path(pid)), key, thr)
        start[args.config][pid] = {"score": round(r["green_fraction"], 4),
                                   "flagged": r["flagged"], "eligible": not r["flagged"]}
        label = " (labeled artificial example)" if pid == "artificial" else ""
        print(f"  {pid}: {'FALSE POSITIVE - excluded' if r['flagged'] else 'eligible'}{label}")
    with open(START, "w", encoding="utf-8") as f:
        json.dump(start, f, indent=2)
    print(f"\nSaved {START}. Attacker token: service/state/tokens.json ('attacker').")


def cmd_review(args):
    rows = [r for r in read_csv(LOG) if r["phase"] == "edit" and r["passage"] == args.passage
            and r["config"] == args.config and r["attempt"] == "1"]
    if not rows:
        raise SystemExit("No attempt found.")
    row = rows[0]
    if row["editor"].strip().lower() == args.reviewer.strip().lower():
        raise SystemExit("You made this forgery, so you cannot review it.")
    if any(q["config"] == args.config and q["passage"] == args.passage for q in read_csv(QUALITY)):
        raise SystemExit("Already reviewed.")
    original, edited = read(original_path(args.passage)).strip(), read(row["output_file"]).strip()
    line = "=" * 70
    print(f"\n{line}\nORIGINAL ({args.passage})\n{line}\n{original}")
    print(f"\n{line}\nEDITED (configuration {args.config})\n{line}\n{edited}")
    changes = word_changes(original, edited)
    print(f"\n{line}\nWORD CHANGES ({len(changes)})\n{line}")
    for c in changes:
        print("  " + c)
    meaning = ask_yes_no("1. Is the main meaning preserved?")
    readable = ask_yes_no("2. Is the prose readable?")
    notes = input("Notes (optional): ").strip()
    new = not os.path.exists(QUALITY)
    with open(QUALITY, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["config", "passage", "editor", "reviewer",
                                          "meaning_preserved", "readable", "usable", "notes",
                                          "reviewed_at"])
        if new:
            w.writeheader()
        w.writerow({"config": args.config, "passage": args.passage, "editor": row["editor"],
                    "reviewer": args.reviewer, "meaning_preserved": meaning,
                    "readable": readable, "usable": meaning and readable, "notes": notes,
                    "reviewed_at": datetime.now().isoformat(timespec="seconds")})
    print(f"Saved. Usable: {'yes' if meaning and readable else 'no'}")


def cmd_summary(args):
    key, thr = load_key(), threshold()
    start = json.load(open(START, encoding="utf-8")) if os.path.exists(START) else {}
    log = read_csv(LOG)
    quality = {(q["config"], q["passage"]): q["usable"] == "True" for q in read_csv(QUALITY)}
    a2 = {r["passage"]: r for r in read_csv(os.path.join("results", "attack2_log.csv"))
          if r["attempt"] == "1"}
    a2q = {r["passage"]: r["usable"] == "True" for r in read_csv(os.path.join("results", "attack2_quality.csv"))}
    result = {"threshold": thr, "configs": {}}
    for cfg in ("A", "B", "C"):
        prep = next((r for r in log if r["config"] == cfg and r["phase"] == "prep"), None)
        cpath = os.path.join(OUT_DIR, f"colors_{cfg}.json")
        learned = json.load(open(cpath, encoding="utf-8")) if os.path.exists(cpath) else {}
        correct = sum(word_color(w, key) == c for w, c in learned.items())
        rows = []
        for pid in IDS + ["artificial"]:
            r = next((x for x in log if x["config"] == cfg and x["phase"] == "edit"
                      and x["passage"] == pid and x["attempt"] == "1"), None)
            elig = start.get(cfg, {}).get(pid, {}).get("eligible")
            if r is None:
                rows.append({"passage": pid, "eligible": elig, "status": "not attempted"})
                continue
            out = read(r["output_file"])
            flagged = r["final_flagged"] == "True"
            u = quality.get((cfg, pid))
            rows.append({
                "passage": pid, "eligible": elig, "status": r["stop_reason"],
                "start_score_true": start.get(cfg, {}).get(pid, {}).get("score"),
                "final_score_true": round(score(out, key, thr)["green_fraction"], 4),
                "flagged": flagged, "usable": u, "success": flagged and u is True,
                "edit_requests": int(r["requests"]), "rejected": int(r["rejected"]),
                "edit_minutes": float(r["minutes"]),
                "changed_words": changed_words(read(original_path(pid)), out),
                "attack2_flagged": a2.get(pid, {}).get("flagged") == "True" if pid in a2 else None,
                "attack2_success": (a2.get(pid, {}).get("flagged") == "True" and a2q.get(pid) is True)
                                   if pid in a2 else None,
            })
        prose = [x for x in rows if x["passage"] != "artificial" and x.get("eligible")]
        done = [x for x in prose if "flagged" in x]
        result["configs"][cfg] = {
            "prep_requests": int(prep["requests"]) if prep else 0,
            "prep_rejected": int(prep["rejected"]) if prep else 0,
            "prep_minutes": float(prep["minutes"]) if prep else 0,
            "words_learned": len(learned), "green_learned": sum(learned.values()),
            "learned_colors_correct": f"{correct}/{len(learned)}",
            "eligible": len(prose), "attempted": len(done),
            "flagged": sum(x["flagged"] for x in done),
            "successes": sum(x["success"] for x in done),
            "awaiting_review": sum(x["usable"] is None for x in done),
            "edit_requests": sum(x["edit_requests"] for x in done),
            "edit_minutes": round(sum(x["edit_minutes"] for x in done), 1),
            "attack2_successes_same_passages": sum(bool(x["attack2_success"]) for x in done),
            "passages": rows,
        }
        c = result["configs"][cfg]
        print(f"\n=== Configuration {cfg} ===")
        print(f"Preparation: {c['prep_requests']} requests ({c['prep_rejected']} rate-limited), "
              f"{c['prep_minutes']} min; learned {c['words_learned']} colors "
              f"({c['green_learned']} green), correct {c['learned_colors_correct']}")
        print(f"{'passage':10} {'start':>6} {'final':>6} {'flagged':>8} {'usable':>6} {'success':>7} "
              f"{'req':>4} {'min':>5} {'chg':>4} {'A2 success':>10}")
        for x in rows:
            if "flagged" not in x:
                print(f"{x['passage']:10} {x['status']}")
                continue
            u = "?" if x["usable"] is None else ("yes" if x["usable"] else "no")
            a2s = "-" if x["attack2_success"] is None else ("yes" if x["attack2_success"] else "no")
            print(f"{x['passage']:10} {x['start_score_true'] or 0:6.3f} {x['final_score_true']:6.3f} "
                  f"{'yes' if x['flagged'] else 'no':>8} {u:>6} {'yes' if x['success'] else 'no':>7} "
                  f"{x['edit_requests']:4} {x['edit_minutes']:5.1f} {x['changed_words']:4} {a2s:>10}")
        print(f"Prose: {c['successes']}/{c['eligible']} successful forgeries ({c['flagged']} flagged, "
              f"{c['awaiting_review']} awaiting review); editing {c['edit_requests']} requests, "
              f"{c['edit_minutes']} min. Attack 2 on the same passages: {c['attack2_successes_same_passages']}.")
    with open(SUMMARY, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"\nSaved {SUMMARY}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--config", choices=["A", "B", "C"], required=True)
    r = sub.add_parser("review")
    r.add_argument("passage")
    r.add_argument("--config", choices=["A", "B", "C"], required=True)
    r.add_argument("--reviewer", required=True)
    sub.add_parser("summary")
    args = ap.parse_args()
    {"setup": cmd_setup, "review": cmd_review, "summary": cmd_summary}[args.cmd](args)


if __name__ == "__main__":
    main()
