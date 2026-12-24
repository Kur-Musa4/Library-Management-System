"""Download ~1000 books from Open Library (free, no key) into data/books.json.

Run once:  python fetch_books.py
"""
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

OUT = Path(__file__).parent / "data" / "books.json"
HEADERS = {"User-Agent": "LibraryManagementSystem/1.0 (student project)"}
TARGET = 1000
PER_SUBJECT = 60
SUBJECTS = [
    "fantasy", "science_fiction", "mystery_and_detective_stories", "romance", "historical_fiction",
    "horror", "thrillers", "biography", "history", "science", "philosophy", "psychology", "poetry",
    "classic_literature", "adventure", "computer_science", "mathematics", "art", "cooking", "travel",
    "business", "self-help", "religion", "politics_and_government", "economics", "music", "health",
    "education", "nature", "humor",
]


def get_json(url, params=None, tries=4):
    for attempt in range(tries):
        try:
            r = requests.get(url, params=params, headers=HEADERS, timeout=30)
            if r.status_code == 200:
                return r.json()
        except (requests.RequestException, ValueError):
            pass
        time.sleep(1.5 * (attempt + 1))
    return None


def clean_description(raw):
    if isinstance(raw, dict):
        raw = raw.get("value", "")
    if not isinstance(raw, str):
        return ""
    raw = re.split(r"\r?\n-{3,}|\r?\n\s*Contains:|\r?\n\s*Source:|\(\[source\]", raw)[0]
    raw = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", raw)   # markdown links
    raw = re.sub(r"https?://\S+", "", raw)
    raw = re.sub(r"[*_]{1,3}", "", raw)
    raw = re.sub(r"\s+", " ", raw).strip()
    return raw[:1200]


def fetch_subject(subject):
    data = get_json(f"https://openlibrary.org/subjects/{subject}.json", {"limit": PER_SUBJECT})
    books = []
    for w in (data or {}).get("works", []):
        authors = [a.get("name") for a in w.get("authors", []) if a.get("name")]
        if not w.get("title") or not authors:
            continue
        subjects = [s for s in w.get("subject", []) if 2 < len(s) < 40 and ":" not in s][:6]
        books.append({"title": w["title"].strip(), "author": authors[0],
                      "genre": subject.replace("_", " ").replace("-", " ").title(),
                      "year": w.get("first_publish_year"), "subjects": subjects,
                      "ol_key": w.get("key"), "description": ""})
    return books


def fetch_description(book):
    data = get_json(f"https://openlibrary.org{book['ol_key']}.json", tries=2)
    book["description"] = clean_description((data or {}).get("description", ""))
    return book


def main():
    candidates, seen = [], set()
    for i, s in enumerate(SUBJECTS, 1):
        print(f"[{i}/{len(SUBJECTS)}] subject: {s}")
        for b in fetch_subject(s):
            key = (b["title"].lower(), b["author"].lower())
            if key not in seen:
                seen.add(key)
                candidates.append(b)
    print(f"{len(candidates)} unique candidates. Fetching descriptions...")
    if not candidates:
        sys.exit("No data downloaded. Check your internet connection and try again.")
    with ThreadPoolExecutor(max_workers=8) as pool:
        for n, _ in enumerate(pool.map(fetch_description, candidates), 1):
            if n % 100 == 0:
                print(f"  {n}/{len(candidates)}")
    for b in candidates:   # synthesize a description when Open Library has none
        if len(b["description"]) < 40:
            themes = ", ".join(b["subjects"][:4]) or b["genre"].lower()
            b["description"] = f"A {b['genre'].lower()} title by {b['author']} exploring {themes}."
    candidates.sort(key=lambda b: not b["ol_key"] or len(b["description"]) < 120)  # real descriptions first
    final = [{k: v for k, v in b.items() if k != "ol_key"} for b in candidates[:TARGET]]
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(final, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"Saved {len(final)} books to {OUT}")
    if len(final) < TARGET:
        print("Fewer than 1000 books were found; run the script again or add more subjects.")


if __name__ == "__main__":
    main()
