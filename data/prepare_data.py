"""Build the 315 passages and the calibration/evaluation split.

Run from the repository's main folder:
    python -m data.prepare_data

Steps:
1. Download each book from Project Gutenberg (cached in data/raw/).
2. Strip the Gutenberg header/footer and non-prose lines (headings, illustrations).
3. Cut passages from consecutive whole paragraphs, spread across each book, no overlap.
4. Split BY BOOK into calibration and evaluation (seeded, before any scoring).
5. Randomly pick 5 evaluation watermark passages for query-access forgery.
6. Save passages, data/metadata.csv, and data/split_record.json.

No detector scores are computed here.
"""
import csv
import json
import os
import random
import re
import urllib.request

# Use the operating system's trusted certificates (fixes CERTIFICATE_VERIFY_FAILED on
# networks or antivirus tools that inspect HTTPS). Optional: install with
#   python -m pip install truststore
try:
    import truststore
    truststore.inject_into_ssl()
except ImportError:
    pass

from detector.scoring import tokenize

SEED = 2026
HERE = os.path.dirname(os.path.abspath(__file__))
RAW_DIR = os.path.join(HERE, "raw")
PASSAGE_DIR = os.path.join(HERE, "passages")

LENGTH_GROUPS = {"short": (30, 99), "medium": (100, 199), "long": (200, 400)}

# Gutenberg ID -> title. 30 books for unmarked passages (10 passages each).
UNMARKED_BOOKS = {
    1342: "Pride and Prejudice", 84: "Frankenstein", 1661: "The Adventures of Sherlock Holmes",
    2701: "Moby Dick", 98: "A Tale of Two Cities", 1260: "Jane Eyre",
    768: "Wuthering Heights", 345: "Dracula", 174: "The Picture of Dorian Gray",
    76: "Adventures of Huckleberry Finn", 1400: "Great Expectations", 158: "Emma",
    205: "Walden", 1232: "The Prince", 2554: "Crime and Punishment",
    120: "Treasure Island", 35: "The Time Machine", 36: "The War of the Worlds",
    219: "Heart of Darkness", 5200: "Metamorphosis", 2814: "Dubliners",
    1184: "The Count of Monte Cristo", 829: "Gulliver's Travels", 730: "Oliver Twist",
    1399: "Anna Karenina", 1257: "The Three Musketeers", 1228: "On the Origin of Species",
    3300: "The Wealth of Nations", 2600: "War and Peace", 64317: "The Great Gatsby",
}

# 3 different books for watermarking (5 passages each, 100-199 words).
WATERMARK_BOOKS = {
    161: "Sense and Sensibility",
    74: "The Adventures of Tom Sawyer",
    43: "The Strange Case of Dr Jekyll and Mr Hyde",
}

PASSAGES_PER_UNMARKED_BOOK = 10
PASSAGES_PER_WATERMARK_BOOK = 5


# ---------- 1. Download ----------

def download_book(book_id):
    """Return the book text, downloading once and caching in data/raw/."""
    os.makedirs(RAW_DIR, exist_ok=True)
    path = os.path.join(RAW_DIR, f"{book_id}.txt")
    if not os.path.exists(path):
        url = f"https://www.gutenberg.org/cache/epub/{book_id}/pg{book_id}.txt"
        req = urllib.request.Request(url, headers={"User-Agent": "course-project"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        with open(path, "wb") as f:          # save the exact bytes (no Windows line-ending change)
            f.write(data)
    with open(path, "rb") as f:
        data = f.read()
    # Normalize line endings the same way on every operating system. "\r\r\n" can appear in
    # copies cached by an older version of this script on Windows.
    data = data.replace(b"\r\r\n", b"\n").replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return data.decode("utf-8-sig", errors="replace")


# ---------- 2. Clean into paragraphs ----------

START_RE = re.compile(r"\*\*\*\s*START OF (THE|THIS) PROJECT GUTENBERG.*?\*\*\*", re.I | re.S)
END_RE = re.compile(r"\*\*\*\s*END OF (THE|THIS) PROJECT GUTENBERG", re.I)
ITALIC_RE = re.compile(r"(?<!\w)_([^_\n]+?)_(?!\w)")
HEADING_RE = re.compile(r"^(chapter|book|part|volume|letter|section|act|scene|stave)\b", re.I)


def strip_gutenberg(text):
    start = START_RE.search(text)
    if start:
        text = text[start.end():]
    end = END_RE.search(text)
    if end:
        text = text[:end.start()]
    return text


def is_prose(par):
    """Keep ordinary prose paragraphs; drop headings, illustrations, tables, notes."""
    words = par.split()
    if len(words) < 8:
        return False
    if HEADING_RE.match(par) or par.isupper():
        return False
    if "[Illustration" in par or "[Footnote" in par or "|" in par:
        return False
    if sum(c.isalpha() for c in par) < 0.6 * len(par):
        return False
    return True


def paragraphs(text):
    body = strip_gutenberg(text)
    blocks = re.split(r"\n[ \t]*\n", body)
    pars = [" ".join(b.split()) for b in blocks]   # join wrapped lines into one line
    pars = [ITALIC_RE.sub(r"\1", p) for p in pars]  # _word_ (Gutenberg italics) -> word
    return [p for p in pars if is_prose(p)]


# ---------- 3. Cut passages ----------

def find_passage(pars, start, stop, lo, hi, used):
    """Find consecutive whole paragraphs in pars[start:stop] with lo..hi words,
    not touching any paragraph index in `used`.

    Returns (first_index, last_index_exclusive, text) or None.
    """
    for i in range(start, stop):
        count, j = 0, i
        while j < stop and count < lo and j not in used:
            count += len(tokenize(pars[j]))
            j += 1
        if lo <= count <= hi and not used.intersection(range(i, j)):
            return i, j, "\n\n".join(pars[i:j])
    return None


def cut_passages(pars, groups):
    """One passage per entry in `groups`, each from its own slice of the book (no overlap)."""
    n = len(pars)
    skip = n // 20                      # skip the first 5% (front matter, prefaces)
    usable = n - skip
    size = usable // len(groups)
    out, used = [], set()
    for k, group in enumerate(groups):
        start, stop = skip + k * size, skip + (k + 1) * size
        lo, hi = LENGTH_GROUPS[group]
        found = find_passage(pars, start, stop, lo, hi, used)
        if found is None:
            # This section has no fit (e.g. very long paragraphs): search the rest of the book.
            found = find_passage(pars, skip, n, lo, hi, used)
        if found is None:
            raise RuntimeError(f"No {group} passage found anywhere; try another book.")
        used.update(range(found[0], found[1]))
        out.append((group, *found))
    return out


def unmarked_groups(book_index):
    """10 length groups per book, rotated so totals stay balanced (about 100 each)."""
    order = ["short", "medium", "long"]
    rot = book_index % 3
    groups = [order[(i + rot) % 3] for i in range(PASSAGES_PER_UNMARKED_BOOK)]
    random.Random(SEED + book_index).shuffle(groups)   # mix positions within the book
    return groups


# ---------- 4-6. Split, select, save ----------

def main():
    os.makedirs(PASSAGE_DIR, exist_ok=True)
    rows, seen = [], set()

    def add(pid, collection, book_id, title, group, first, last, text):
        words = tokenize(text)
        key = " ".join(words)
        if key in seen:
            raise RuntimeError(f"Duplicate passage text at {pid}.")
        seen.add(key)
        with open(os.path.join(PASSAGE_DIR, f"{pid}.txt"), "w", encoding="utf-8") as f:
            f.write(text + "\n")
        rows.append({
            "id": pid, "collection": collection, "book_id": book_id, "title": title,
            "length_group": group, "set": None,
            "total_words": len(words), "distinct_words": len(set(words)),
            "first_paragraph": first, "last_paragraph": last - 1,
        })

    # Unmarked passages: u001-u300
    n = 0
    for b, (book_id, title) in enumerate(UNMARKED_BOOKS.items()):
        print(f"Unmarked: {title}")
        pars = paragraphs(download_book(book_id))
        for group, first, last, text in cut_passages(pars, unmarked_groups(b)):
            n += 1
            add(f"u{n:03d}", "unmarked", book_id, title, group, first, last, text)

    # Watermark passages: wm001-wm015
    n = 0
    for book_id, title in WATERMARK_BOOKS.items():
        print(f"Watermark: {title}")
        pars = paragraphs(download_book(book_id))
        for group, first, last, text in cut_passages(pars, ["medium"] * PASSAGES_PER_WATERMARK_BOOK):
            n += 1
            add(f"wm{n:03d}", "watermark", book_id, title, group, first, last, text)

    # Split BY BOOK (seeded) before any scoring.
    rng = random.Random(SEED)
    unmarked_ids = list(UNMARKED_BOOKS)
    rng.shuffle(unmarked_ids)
    calib_books = set(unmarked_ids[:15])

    wm_ids = list(WATERMARK_BOOKS)
    rng.shuffle(wm_ids)
    calib_books.add(wm_ids[0])                     # 1 watermark book -> 5 calibration passages

    for r in rows:
        r["set"] = "calibration" if r["book_id"] in calib_books else "evaluation"

    # Renumber watermark passages so wm001-wm005 = calibration, wm006-wm015 = evaluation.
    wm_rows = sorted((r for r in rows if r["collection"] == "watermark"),
                     key=lambda r: (r["set"] != "calibration", r["id"]))
    renames = {}
    for i, r in enumerate(wm_rows, start=1):
        renames[r["id"]] = f"wm{i:03d}"
    for old in renames:
        os.rename(os.path.join(PASSAGE_DIR, f"{old}.txt"),
                  os.path.join(PASSAGE_DIR, f"{old}.tmp"))
    for old, new in renames.items():
        os.rename(os.path.join(PASSAGE_DIR, f"{old}.tmp"),
                  os.path.join(PASSAGE_DIR, f"{new}.txt"))
    for r in wm_rows:
        r["id"] = renames[r["id"]]
    rows.sort(key=lambda r: (r["collection"] != "unmarked", r["id"]))

    # Check the project's rules.
    summary = {}
    for s in ("calibration", "evaluation"):
        u = [r for r in rows if r["collection"] == "unmarked" and r["set"] == s]
        w = [r for r in rows if r["collection"] == "watermark" and r["set"] == s]
        by_group = {g: sum(r["length_group"] == g for r in u) for g in LENGTH_GROUPS}
        summary[s] = {"unmarked": len(u), "watermark": len(w), "unmarked_by_length": by_group,
                      "books": sorted({r["title"] for r in u + w})}
        assert len(u) == 150, f"{s}: expected 150 unmarked, got {len(u)}"
        assert len(w) == (5 if s == "calibration" else 10), f"{s}: wrong watermark count"
        for g, c in by_group.items():
            assert c >= 30, f"{s}: only {c} {g} passages (need at least 30)"

    # Pick 5 of the 10 evaluation watermark passages for query-access forgery.
    eval_wm = sorted(r["id"] for r in rows if r["collection"] == "watermark"
                     and r["set"] == "evaluation")
    forgery = sorted(random.Random(SEED).sample(eval_wm, 5))
    for r in rows:
        r["query_forgery"] = r["id"] in forgery

    with open(os.path.join(HERE, "metadata.csv"), "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    record = {
        "seed": SEED,
        "source": "Project Gutenberg plain-text UTF-8 editions",
        "source_documents": len(UNMARKED_BOOKS) + len(WATERMARK_BOOKS),
        "split_method": "Seeded shuffle of books; first 15 unmarked books -> calibration, "
                        "rest -> evaluation. One watermark book -> calibration, two -> "
                        "evaluation. All passages from a book share a set. "
                        "Made before any detector scores were computed.",
        "query_forgery_selection_method": "random.Random(2026).sample over the 10 evaluation "
                                          "watermark IDs, before any scoring",
        "query_forgery_passages": forgery,
        "summary": summary,
    }
    with open(os.path.join(HERE, "split_record.json"), "w", encoding="utf-8") as f:
        json.dump(record, f, indent=2)

    print(json.dumps(summary, indent=2))
    print("Query-forgery passages:", forgery)
    print(f"Done: {len(rows)} passages saved.")


if __name__ == "__main__":
    main()