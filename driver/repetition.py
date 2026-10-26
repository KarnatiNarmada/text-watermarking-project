"""Repetition analysis: how repeated words affect scores.

Run from the repository's main folder:
    python -m driver.repetition --set eval     (or --set calib)

Three parts:
1. Artificial example: one word repeated 1,000 times scores exactly 0 or 1.
2. The most repetitive unmarked passage in the set (lowest distinct/total ratio):
   its score counting every occurrence vs. counting each distinct word once.
3. The most frequent words across all 300 unmarked passages and their colors, which shift
   every passage's score in the same direction.

Output: results/repetition_<set>.json and results/repetition_<set>.md
"""
import argparse
import csv
import json
import os
from collections import Counter

from detector.scoring import load_key, score, tokenize, word_color

SET_NAMES = {"calib": "calibration", "eval": "evaluation"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["calib", "eval"], required=True)
    args = ap.parse_args()
    key = load_key("key.bin")

    with open(os.path.join("data", "metadata.csv"), encoding="utf-8") as f:
        meta = [r for r in csv.DictReader(f) if r["collection"] == "unmarked"]
    texts = {}
    for r in meta:
        with open(os.path.join("data", "passages", f"{r['id']}.txt"), encoding="utf-8") as f:
            texts[r["id"]] = tokenize(f.read())

    md = [f"## Repetition analysis ({SET_NAMES[args.set]} set)", ""]

    # 1. Artificial example
    examples = []
    for w in ["the", "book", "garden"]:
        s = score(f"{w} " * 1000, key, 0.5)
        examples.append({"word": w, "occurrences": 1000, "distinct": s["distinct_words"],
                         "score": s["green_fraction"]})
    md += ["### 1. Artificial example (labeled; not a real passage)", "",
           "| Text | Total words | Distinct words | Score |", "|---|---|---|---|"]
    md += [f"| \"{e['word']}\" x 1000 | 1000 | 1 | {e['score']:.0f} |" for e in examples]
    md += ["", "Repeating one word gives a score of exactly 0 or 1: 1,000 occurrences reflect a "
               "single color assignment.", ""]

    # 2. Most repetitive passage in the chosen set
    in_set = [r for r in meta if r["set"] == SET_NAMES[args.set]]
    def ratio(r):
        words = texts[r["id"]]
        return len(set(words)) / len(words)
    r = min(in_set, key=ratio)
    words = texts[r["id"]]
    counts = Counter(words)
    by_occurrence = sum(word_color(w, key) for w in words) / len(words)
    by_distinct = sum(word_color(w, key) for w in counts) / len(counts)
    top = counts.most_common(10)
    top_share = sum(c for _, c in top) / len(words)
    md += [f"### 2. Most repetitive passage: {r['id']} ({r['title']}, {r['length_group']})", "",
           f"Total words {len(words)}, distinct words {len(counts)} "
           f"(ratio {len(counts) / len(words):.2f}).", "",
           f"- Score counting every occurrence (the detector's rule): **{by_occurrence:.3f}**",
           f"- Score counting each distinct word once: **{by_distinct:.3f}**",
           f"- The 10 most repeated words make up {100 * top_share:.0f}% of the passage.", "",
           "| Word | Occurrences | Color |", "|---|---|---|"]
    md += [f"| {w} | {c} | {'green' if word_color(w, key) else 'red'} |" for w, c in top]
    md.append("")

    # 3. Most frequent words across all unmarked passages
    corpus = Counter(w for ws in texts.values() for w in ws)
    total = sum(corpus.values())
    top20 = corpus.most_common(20)
    green_share = sum(c for w, c in top20 if word_color(w, key)) / total
    top20_share = sum(c for _, c in top20) / total
    md += ["### 3. Most frequent words across all 300 unmarked passages", "",
           f"The 20 most frequent words make up {100 * top20_share:.0f}% of all words. "
           f"Green ones among them account for {100 * green_share:.0f}% of all words "
           f"(an even split would give {50 * top20_share:.0f}%).", "",
           "| Word | Share of all words | Color |", "|---|---|---|"]
    md += [f"| {w} | {100 * c / total:.1f}% | {'green' if word_color(w, key) else 'red'} |"
           for w, c in top20]
    md += ["", "Because each frequent word has one fixed color in every passage, a few words "
               "shift all passages' scores in the same direction, and passages behave as if they "
               "had far fewer independent words than their length suggests. This widens the spread "
               "of unmarked scores and explains why the median is not exactly 0.50."]

    res = {"artificial": examples,
           "most_repetitive": {"id": r["id"], "title": r["title"], "total": len(words),
                               "distinct": len(counts), "score_occurrences": by_occurrence,
                               "score_distinct": by_distinct,
                               "top_words": [[w, c, word_color(w, key)] for w, c in top]},
           "corpus_top20": [[w, c / total, word_color(w, key)] for w, c in top20],
           "top20_share": top20_share, "top20_green_share": green_share}
    with open(os.path.join("results", f"repetition_{args.set}.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    with open(os.path.join("results", f"repetition_{args.set}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md))
    print(f"\nSaved results/repetition_{args.set}.json and results/repetition_{args.set}.md")


if __name__ == "__main__":
    main()
