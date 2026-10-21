"""Score the unmarked passages of one set and count flags per threshold.

Run from the repository's main folder:
    python -m driver.score_passages --set calib
    python -m driver.score_passages --set eval      # only after config.json is frozen

Calibration: tests several candidate thresholds so the team can choose one.
Evaluation:  uses ONLY the frozen threshold from config.json (refuses to run without it).

Outputs (saved in results/):
    scores_<set>.csv     one row per passage: score, decision(s), word counts
    summary_<set>.json   flagged counts by length group, min/median/max score
"""
import argparse
import csv
import hashlib
import json
import os
import statistics

from detector.scoring import load_key, score

CANDIDATES = [0.55, 0.60, 0.65, 0.70]
GROUPS = ["short", "medium", "long"]
SET_NAMES = {"calib": "calibration", "eval": "evaluation"}


def read_metadata():
    with open(os.path.join("data", "metadata.csv"), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_passage(pid):
    with open(os.path.join("data", "passages", f"{pid}.txt"), encoding="utf-8") as f:
        return f.read()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--set", choices=["calib", "eval"], required=True)
    args = parser.parse_args()
    set_name = SET_NAMES[args.set]

    # Evaluation must use settings frozen during calibration.
    if args.set == "eval":
        if not os.path.exists("config.json"):
            raise SystemExit("config.json not found. Freeze the settings before evaluation.")
        with open("config.json", encoding="utf-8") as f:
            thresholds = [json.load(f)["threshold"]]
    else:
        thresholds = CANDIDATES

    key = load_key("key.bin")
    fingerprint = hashlib.sha256(key).hexdigest()[:12]
    print(f"Key fingerprint: {fingerprint}")

    rows = [r for r in read_metadata()
            if r["collection"] == "unmarked" and r["set"] == set_name]
    print(f"Scoring {len(rows)} unmarked {set_name} passages...")

    results = []
    for r in rows:
        s = score(read_passage(r["id"]), key, thresholds[0])
        out = {
            "id": r["id"], "title": r["title"], "length_group": r["length_group"],
            "green_fraction": round(s["green_fraction"], 4),
            "green_count": s["green_count"],
            "total_words": s["total_words"],
            "distinct_words": s["distinct_words"],
        }
        for t in thresholds:
            out[f"flagged_{t:.2f}"] = s["green_fraction"] > t   # strictly greater
        results.append(out)

    os.makedirs("results", exist_ok=True)
    with open(os.path.join("results", f"scores_{args.set}.csv"), "w",
              newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]))
        writer.writeheader()
        writer.writerows(results)

    # Flag counts by length group for each threshold.
    fractions = [r["green_fraction"] for r in results]
    summary = {
        "set": set_name,
        "key_fingerprint": fingerprint,
        "passages": len(results),
        "green_fraction": {"min": min(fractions), "median": statistics.median(fractions),
                           "max": max(fractions)},
        "tested_by_length": {g: sum(r["length_group"] == g for r in results) for g in GROUPS},
        "flagged": {},
    }
    print(f"\nGreen fraction: min {min(fractions):.3f}, "
          f"median {statistics.median(fractions):.3f}, max {max(fractions):.3f}\n")
    header = f"{'Threshold':>9} | " + " | ".join(
        f"{g.capitalize()} ({summary['tested_by_length'][g]})" for g in GROUPS) + \
        f" | All ({len(results)})"
    print(header)
    print("-" * len(header))
    for t in thresholds:
        col = f"flagged_{t:.2f}"
        by_group = {g: sum(r[col] for r in results if r["length_group"] == g) for g in GROUPS}
        total = sum(by_group.values())
        summary["flagged"][f"{t:.2f}"] = {**by_group, "all": total,
                                          "rate": round(total / len(results), 4)}
        print(f"{t:>9.2f} | " + " | ".join(
            f"{by_group[g]:>{len(g) + 4 + len(str(summary['tested_by_length'][g]))}}"
            for g in GROUPS) + f" | {total:>{6 + len(str(len(results)))}}")

    if args.set == "eval":
        t = f"{thresholds[0]:.2f}"
        fp = summary["flagged"][t]["all"]
        print(f"\nFalse-positive rate at {t}: {fp}/{len(results)} = {fp / len(results):.2%}")
        if fp == 0:
            print(f"Zero errors: approximate 95% upper bound = 3/{len(results)} "
                  f"= {3 / len(results):.1%}")

    with open(os.path.join("results", f"summary_{args.set}.json"), "w",
              encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    print(f"\nSaved results/scores_{args.set}.csv and results/summary_{args.set}.json")


if __name__ == "__main__":
    main()
