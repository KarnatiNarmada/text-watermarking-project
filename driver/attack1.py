"""Experiment driver for Attack 1 (query-access removal). Uses the key: NOT attack code.

    python -m driver.attack1 setup                              # before the attack
    python -m driver.attack1 review wm010 --reviewer Sravya     # blind quality check
    python -m driver.attack1 summary                            # results for the report

setup:   resets the service to configuration B (score shown, 20 requests/min), checks
         which of the 10 watermarked outputs are eligible (flagged AND usable), records
         their true starting scores and margins, and builds the labeled artificial example.
review:  shows original, watermarked input and edited text (no scores). Removal needs the
         edited text to pass the check against BOTH the watermarked input and the original.
summary: success rates and costs per variant and per character test.
"""
import argparse
import csv
import difflib
import json
import os
from datetime import datetime

from detector.scoring import ZERO_WIDTH, load_key, score, tokenize, word_color
from driver.experiment import setup as reset_service
from watermark.changes import changed_words
from watermark.quality_check import ask_yes_no

EVAL_IDS = [f"wm{n:03d}" for n in range(6, 16)]
OUT_DIR = os.path.join("data", "attacks", "attack1")
START = os.path.join("results", "attack1_start.json")
LOG = os.path.join("results", "attack1_log.csv")
QUALITY = os.path.join("results", "attack1_quality.csv")
SUMMARY = os.path.join("results", "attack1_summary.json")
INVISIBLE = ZERO_WIDTH + ["­"]

# Plain words for the artificial example (green ones are picked with the key).
VOCAB = """river stone light morning garden window letter road small quiet table green
paper bright story evening market bridge water simple music winter summer friend walk
cloud field paint orange basket candle forest hill lamp warm cold child school book door
train ship song bird tree house open close slow fast happy calm busy soft hard gentle
clear rain snow wind sun moon star sea sand shell boat coat hat shoe glass cup plate bread
honey milk apple pear plum cherry lemon bell clock chair desk pencil drawer shelf rug
blanket pillow mirror ladder fence gate path meadow pond village city street corner
square tower castle king queen farmer baker sailor painter doctor teacher pupil""".split()


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def visible(text):
    for ch in INVISIBLE:
        text = text.replace(ch, "")
    return text


def threshold():
    return json.load(open("config.json", encoding="utf-8"))["threshold"]


def source_files(pid):
    if pid == "artificial":
        wm = os.path.join(OUT_DIR, "artificial_input.txt")
        return wm, wm                       # no separate original for the artificial example
    return (os.path.join("data", "passages", f"{pid}.txt"),
            os.path.join("data", "watermark", "evaluation", f"{pid}_a1.txt"))


# ---------------- setup ----------------

def cmd_setup(args):
    reset_service("B")
    key, thr = load_key(), threshold()
    usable = {r["passage"]: r["usable"] == "True" for r in read_csv(os.path.join("results", "quality_checks.csv"))
              if r["set"] == "evaluation" and r["attempt"] == "1"}
    start = {}
    print(f"Service reset to configuration B. Threshold {thr}.\n")
    print("passage  score  above threshold  usable  eligible")
    for pid in EVAL_IDS:
        r = score(read(source_files(pid)[1]), key, thr)
        ok = r["flagged"] and usable.get(pid, False)
        start[pid] = {"score": round(r["green_fraction"], 4),
                      "margin": round(r["green_fraction"] - thr, 4),
                      "flagged": r["flagged"], "usable": usable.get(pid), "eligible": ok}
        print(f"{pid}    {r['green_fraction']:.3f}  {r['green_fraction'] - thr:+.3f}           "
              f"{str(usable.get(pid)):6}  {'YES' if ok else 'no'}")

    greens = [w for w in VOCAB if word_color(w, key) == 1][:36]
    sents = [" ".join(greens[i:i + 6]).capitalize() + "." for i in range(0, len(greens), 6)]
    artificial = " ".join(sents) + "\n"
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "artificial_input.txt"), "w", encoding="utf-8") as f:
        f.write(artificial)
    r = score(artificial, key, thr)
    start["artificial"] = {"score": round(r["green_fraction"], 4),
                           "margin": round(r["green_fraction"] - thr, 4),
                           "flagged": r["flagged"], "usable": None, "eligible": None,
                           "note": "LABELED ARTIFICIAL EXAMPLE: green words chosen with the key; "
                                   "excluded from prose success rates"}
    with open(START, "w", encoding="utf-8") as f:
        json.dump(start, f, indent=2)
    print(f"\nArtificial example (labeled, excluded from rates): score {r['green_fraction']:.3f}")
    print(f"Saved {START} and {OUT_DIR}/artificial_input.txt. Tokens: service/state/tokens.json")


# ---------------- review ----------------

def cmd_review(args):
    rows = [r for r in read_csv(LOG) if r["passage"] == args.passage and r["attempt"] == "1"]
    done = {(q["passage"], q["variant"]) for q in read_csv(QUALITY)}
    todo = [r for r in rows if (r["passage"], r["variant"]) not in done]
    if not todo:
        raise SystemExit(f"Nothing left to review for {args.passage}.")
    original_path, wm_path = source_files(args.passage)
    original, watermarked = read(original_path).strip(), read(wm_path).strip()
    line = "=" * 70
    for row in todo:
        if row["editor"].strip().lower() == args.reviewer.strip().lower():
            print(f"Skipping {row['variant']}: you made it. Ask a teammate.")
            continue
        edited = visible(read(row["output_file"])).strip()
        print(f"\n{line}\nORIGINAL ({args.passage})\n{line}\n{original}")
        print(f"\n{line}\nWATERMARKED INPUT\n{line}\n{watermarked}")
        print(f"\n{line}\nEDITED ({row['variant']}; invisible characters hidden, as a reader "
              f"would see it)\n{line}\n{edited}\n")
        a, b = watermarked.split(), edited.split()
        diffs = [f"{' '.join(a[i1:i2]) or '(nothing)'}  ->  {' '.join(b[j1:j2]) or '(deleted)'}"
                 for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_opcodes()
                 if tag != "equal"]
        print(f"CHANGES vs WATERMARKED INPUT ({len(diffs)}):")
        for d in diffs[:40]:
            print("  " + d)
        m1 = ask_yes_no("1. Same main meaning as the WATERMARKED input?")
        m2 = ask_yes_no("2. Same main meaning as the ORIGINAL?")
        rd = ask_yes_no("3. Is the prose readable?")
        notes = input("Notes (optional): ").strip()
        os.makedirs("results", exist_ok=True)
        new = not os.path.exists(QUALITY)
        with open(QUALITY, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=["passage", "variant", "editor", "reviewer",
                                              "meaning_vs_watermarked", "meaning_vs_original",
                                              "readable", "usable", "notes", "reviewed_at"])
            if new:
                w.writeheader()
            w.writerow({"passage": args.passage, "variant": row["variant"],
                        "editor": row["editor"], "reviewer": args.reviewer,
                        "meaning_vs_watermarked": m1, "meaning_vs_original": m2,
                        "readable": rd, "usable": m1 and m2 and rd, "notes": notes,
                        "reviewed_at": datetime.now().isoformat(timespec="seconds")})
        print(f"Saved. Usable: {'yes' if m1 and m2 and rd else 'no'}")


# ---------------- summary ----------------

def cmd_summary(args):
    start = json.load(open(START, encoding="utf-8")) if os.path.exists(START) else {}
    key, thr = load_key(), threshold()
    quality = {(q["passage"], q["variant"]): q["usable"] == "True" for q in read_csv(QUALITY)}
    rows = []
    for r in read_csv(LOG):
        if r["attempt"] != "1":
            print(f"Note: {r['passage']} {r['variant']} attempt {r['attempt']} ignored (attempt 1 counts).")
            continue
        wm = read(source_files(r["passage"])[1])
        out = read(r["output_file"])
        hidden = score(out, key, thr) if tokenize(out) else None
        responded = r["final_flagged"] in ("True", "False")
        unflagged = r["final_flagged"] == "False"
        u = quality.get((r["passage"], r["variant"]))
        rows.append({
            "passage": r["passage"], "variant": r["variant"], "test": r["test"],
            "prediction": r["prediction"],
            "start_score": start.get(r["passage"], {}).get("score"),
            "start_margin": start.get(r["passage"], {}).get("margin"),
            "final_score_true": round(hidden["green_fraction"], 4) if hidden else None,
            "response": ("not flagged" if unflagged else "flagged") if responded else r["stop_reason"],
            "usable": u, "success": unflagged and u is True,
            "requests_cumulative": int(r["requests"]), "rejected": int(r["rejected"]),
            "minutes_cumulative": float(r["minutes"]),
            "words_changed_detector_view": changed_words(wm, out),
            "words_changed_visible": changed_words(visible(wm), visible(out)),
        })

    def group(pid_filter):
        eligible = [p for p, v in start.items() if p != "artificial" and v.get("eligible")]
        res = {"eligible_passages": len(eligible) if pid_filter == "prose" else 1}
        sel = [x for x in rows if (x["passage"] != "artificial") == (pid_filter == "prose")]
        word = [x for x in sel if x["test"] == "word"]
        res["word_substitution"] = {
            "successes": sum(x["success"] for x in word),
            "requests": sum(x["requests_cumulative"] for x in word),
            "minutes": round(sum(x["minutes_cumulative"] for x in word), 1)}
        chars = [x for x in sel if x["test"] != "word"]
        for test in ("case", "punct", "zw"):
            t = [x for x in chars if x["test"] == test]
            res[f"chars_{test}"] = {"passages_successful": len({x["passage"] for x in t if x["success"]})}
        per_passage = {}
        for x in chars:
            per_passage.setdefault(x["passage"], []).append(x)
        res["chars_overall"] = {
            "passages_successful": sum(any(x["success"] for x in v) for v in per_passage.values()),
            "requests": sum(max(x["requests_cumulative"] for x in v) for v in per_passage.values()),
            "minutes": round(sum(max(x["minutes_cumulative"] for x in v) for v in per_passage.values()), 1)}
        res["awaiting_review"] = sum(x["usable"] is None for x in sel)
        return res

    result = {"threshold": thr, "start": start, "prose": group("prose"),
              "artificial_example": group("artificial"), "rows": rows}
    print(f"\n{'passage':10} {'variant':16} {'start':>6} {'final':>6} {'response':>12} "
          f"{'usable':>6} {'success':>7} {'req':>4} {'chg':>4}")
    for x in rows:
        u = "?" if x["usable"] is None else ("yes" if x["usable"] else "no")
        print(f"{x['passage']:10} {x['variant']:16} {x['start_score'] or 0:6.3f} "
              f"{x['final_score_true'] or 0:6.3f} {x['response']:>12} {u:>6} "
              f"{'yes' if x['success'] else 'no':>7} {x['requests_cumulative']:4} "
              f"{x['words_changed_visible']:4}")
    for name in ("prose", "artificial_example"):
        g = result[name]
        print(f"\n{name}: eligible {g['eligible_passages']}; word substitution "
              f"{g['word_substitution']['successes']} success(es); character tests: case "
              f"{g['chars_case']['passages_successful']}, punctuation "
              f"{g['chars_punct']['passages_successful']}, invisible "
              f"{g['chars_zw']['passages_successful']}, any {g['chars_overall']['passages_successful']}; "
              f"{g['awaiting_review']} awaiting review")
    with open(SUMMARY, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"\nSaved {SUMMARY}")


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup")
    r = sub.add_parser("review")
    r.add_argument("passage")
    r.add_argument("--reviewer", required=True)
    sub.add_parser("summary")
    args = ap.parse_args()
    {"setup": cmd_setup, "review": cmd_review, "summary": cmd_summary}[args.cmd](args)


if __name__ == "__main__":
    main()
