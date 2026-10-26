"""Summarize results for the report.

Run from the repository's main folder:
    python -m driver.summarize --set calib     # threshold decision table (before freezing)
    python -m driver.summarize --set eval      # final results (after evaluation)

Inputs: results/summary_<set>.json (from driver.score_passages), results/watermark_log.csv,
results/quality_checks.csv, data/watermark/..., key.bin, and config.json (eval only).
Watermark scores are recomputed from the saved output files, not copied from the log.

Outputs: results/<set>_results.json and results/<set>_tables.md (tables ready for the report).
"""
import argparse
import csv
import json
import math
import os
import statistics

from detector.scoring import load_key, score

CANDIDATES = [0.55, 0.60, 0.65, 0.70]
GROUPS = ["short", "medium", "long"]
SET_NAMES = {"calib": "calibration", "eval": "evaluation"}
ANNUAL_VOLUME = 10_000


def wilson(k, n, z=1.96):
    """Approximate 95% confidence interval for a rate k/n (Wilson score interval)."""
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def pct(x):
    return f"{100 * x:.1f}%"


def watermark_outputs(set_name, key, choose):
    """One row per watermark passage in the set, with recomputed score and quality result."""
    log = [r for r in read_csv(os.path.join("results", "watermark_log.csv")) if r["set"] == set_name]
    quality = read_csv(os.path.join("results", "quality_checks.csv"))
    by_passage = {}
    for r in log:
        by_passage.setdefault(r["passage"], []).append(r)
    out, warnings = [], []
    for pid in sorted(by_passage):
        attempts = sorted(by_passage[pid], key=lambda r: int(r["attempt"]))
        if choose == "first" and len(attempts) > 1:
            warnings.append(f"{pid} has {len(attempts)} evaluation attempts; using attempt 1.")
        r = attempts[0] if choose == "first" else attempts[-1]
        with open(r["output_file"], encoding="utf-8") as f:
            final = score(f.read(), key, 0.5)["green_fraction"]
        with open(os.path.join("data", "passages", f"{pid}.txt"), encoding="utf-8") as f:
            start = score(f.read(), key, 0.5)["green_fraction"]
        checks = [q for q in quality if q["passage"] == pid and q["attempt"] == r["attempt"]]
        usable = None
        if checks:
            usable = all(q["usable"] == "True" for q in checks)
        out.append({
            "passage": pid, "attempt": int(r["attempt"]), "editor": r["editor"],
            "start": round(start, 4), "final": round(final, 4),
            "target": float(r["target"]), "reached_target": final >= float(r["target"]),
            "changed_words": int(r["changed_words"]), "minutes": float(r["minutes_spent"]),
            "stop_reason": r["stop_reason"],
            "meaning_preserved": [q["meaning_preserved"] == "True" for q in checks],
            "readable": [q["readable"] == "True" for q in checks],
            "reviewers": [q["reviewer"] for q in checks],
            "usable": usable,
        })
    return out, warnings


def passage_table(outputs, threshold=None):
    head = "| Passage | Editor | Start | Final | Change | Words changed | Minutes | Stop reason |"
    if threshold is not None:
        head += " Flagged |"
    head += " Usable (reviewer) |"
    lines = [head, "|" + "---|" * (head.count("|") - 1)]
    for o in outputs:
        usable = "pending" if o["usable"] is None else \
            ("yes" if o["usable"] else "no") + f" ({', '.join(o['reviewers'])})"
        row = (f"| {o['passage']} | {o['editor']} | {o['start']:.3f} | {o['final']:.3f} | "
               f"{o['final'] - o['start']:+.3f} | {o['changed_words']} | {o['minutes']:.1f} | "
               f"{o['stop_reason']} |")
        if threshold is not None:
            row += f" {'yes' if o['final'] > threshold else 'no'} |"
        lines.append(row + f" {usable} |")
    return "\n".join(lines)


def calibration(key):
    with open(os.path.join("results", "summary_calib.json"), encoding="utf-8") as f:
        unmarked = json.load(f)
    outputs, warnings = watermark_outputs("calibration", key, choose="latest")
    n_u, n_w = unmarked["passages"], len(outputs)

    rows = []
    for t in CANDIDATES:
        fp = unmarked["flagged"][f"{t:.2f}"]["all"]
        caught = sum(o["final"] > t for o in outputs)
        rows.append({"threshold": t, "unmarked_flagged": fp, "unmarked_rate": fp / n_u,
                     "watermark_flagged": caught, "watermark_unflagged": n_w - caught})

    md = ["## Calibration: choosing the threshold", "",
          f"Unmarked calibration passages: {n_u}. Watermarked calibration outputs: {n_w} "
          "(latest attempt per passage).", "",
          "| Threshold | Unmarked flagged (false positives) | Watermark outputs flagged | "
          "Watermark outputs unflagged |", "|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['threshold']:.2f} | {r['unmarked_flagged']}/{n_u} "
                  f"({pct(r['unmarked_rate'])}) | {r['watermark_flagged']}/{n_w} | "
                  f"{r['watermark_unflagged']}/{n_w} |")
    md += ["", "Unmarked calibration passages flagged, by length group:", "",
           "| Threshold | " + " | ".join(f"{g.capitalize()} ({unmarked['tested_by_length'][g]})"
                                       for g in GROUPS) + " |", "|---|---|---|---|"]
    for t in CANDIDATES:
        f_ = unmarked["flagged"][f"{t:.2f}"]
        md.append(f"| {t:.2f} | " + " | ".join(str(f_[g]) for g in GROUPS) + " |")
    md += ["", "### Watermarking calibration outputs", "", passage_table(outputs)]
    gains = [o["final"] - o["start"] for o in outputs]
    if gains:
        md += ["", f"Score change from editing: min {min(gains):+.3f}, "
                   f"median {statistics.median(gains):+.3f}, max {max(gains):+.3f}. "
                   f"Starting scores: min {min(o['start'] for o in outputs):.3f}, "
                   f"max {max(o['start'] for o in outputs):.3f}."]
    return {"thresholds": rows, "watermark_outputs": outputs}, md, warnings


def evaluation(key):
    if not os.path.exists("config.json"):
        raise SystemExit("config.json not found. Freeze settings before summarizing evaluation.")
    with open("config.json", encoding="utf-8") as f:
        cfg = json.load(f)
    t = cfg["threshold"]
    with open(os.path.join("results", "summary_eval.json"), encoding="utf-8") as f:
        unmarked = json.load(f)
    n_u = unmarked["passages"]
    flagged = unmarked["flagged"][f"{t:.2f}"]
    fp = flagged["all"]
    lo, hi = wilson(fp, n_u)

    outputs, warnings = watermark_outputs("evaluation", key, choose="first")
    n_w = len(outputs)
    if n_w != 10:
        warnings.append(f"Expected 10 evaluation watermark attempts, found {n_w}.")
    detected = sum(o["final"] > t for o in outputs)
    reached = sum(o["reached_target"] for o in outputs)
    usable_flagged = sum(bool(o["usable"]) and o["final"] > t for o in outputs)
    pending = sum(o["usable"] is None for o in outputs)

    res = {
        "threshold": t, "target": cfg["target"], "minutes": cfg["minutes"],
        "unmarked": {"tested": n_u, "flagged": fp, "rate": fp / n_u, "ci95": [lo, hi],
                     "rule_of_three_upper": 3 / n_u if fp == 0 else None,
                     "by_length": {g: {"flagged": flagged[g],
                                       "tested": unmarked["tested_by_length"][g]} for g in GROUPS}},
        "watermark": {"attempts": n_w, "detected": detected, "reached_target": reached,
                      "usable_and_flagged": usable_flagged, "quality_pending": pending},
        "annual": {"volume": ANNUAL_VOLUME, "expected_false_flags": fp / n_u * ANNUAL_VOLUME,
                   "range": [lo * ANNUAL_VOLUME, hi * ANNUAL_VOLUME]},
        "watermark_outputs": outputs,
    }
    md = [f"## Evaluation results (threshold {t:.2f}, target {cfg['target']:.2f}, "
          f"{cfg['minutes']} min)", "",
          "| Measurement | Result |", "|---|---|",
          f"| Unmarked false-positive rate | {fp}/{n_u} = {pct(fp / n_u)} "
          f"(95% interval {pct(lo)} to {pct(hi)}) |",
          f"| Detection rate on watermarking outputs | {detected}/{n_w} |",
          f"| Usable watermarking success rate | {usable_flagged}/{n_w}"
          + (f" ({pending} quality checks pending)" if pending else "") + " |",
          f"| Attempts that reached the target | {reached}/{n_w} |", ""]
    if fp == 0:
        md.append(f"No unmarked passage was flagged. By the 3/n rule, the true false-positive "
                  f"rate could still be up to about 3/{n_u} = {pct(3 / n_u)}.")
        md.append("")
    md += ["Unmarked evaluation passages flagged, by length group:", "",
           "| Length group | Flagged / tested |", "|---|---|"]
    for g in GROUPS:
        md.append(f"| {g.capitalize()} | {flagged[g]}/{unmarked['tested_by_length'][g]} |")
    md += ["", f"Annual false flags: at {ANNUAL_VOLUME:,} unmarked submissions per year and a "
               f"{pct(fp / n_u)} false-positive rate, about {fp / n_u * ANNUAL_VOLUME:.0f} "
               f"innocent submissions would be flagged (range {lo * ANNUAL_VOLUME:.0f} to "
               f"{hi * ANNUAL_VOLUME:.0f}).",
           "", "### Watermarking evaluation outputs", "", passage_table(outputs, t)]
    return res, md, warnings


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["calib", "eval"], required=True)
    args = ap.parse_args()
    key = load_key("key.bin")
    res, md, warnings = calibration(key) if args.set == "calib" else evaluation(key)

    os.makedirs("results", exist_ok=True)
    with open(os.path.join("results", f"{SET_NAMES[args.set]}_results.json"), "w",
              encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    with open(os.path.join("results", f"{SET_NAMES[args.set]}_tables.md"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md))
    for w in warnings:
        print("WARNING:", w)
    print(f"\nSaved results/{SET_NAMES[args.set]}_results.json and "
          f"results/{SET_NAMES[args.set]}_tables.md")


if __name__ == "__main__":
    main()
