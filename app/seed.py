import json
import random

from . import config, db


def seed_books(path=None):
    """Load data/books.json into an empty catalogue. Returns number loaded, or -1 if file is missing."""
    if db.row("SELECT COUNT(*) c FROM books")["c"]:
        return 0
    path = path or config.BOOKS_JSON
    if not path.exists():
        return -1
    data = json.loads(path.read_text(encoding="utf-8"))
    rng = random.Random(42)
    batch = []
    for b in data:
        copies = rng.choice([1, 2, 2, 3, 3, 4, 5])
        batch.append((b["title"], b["author"], b.get("genre", ""), b.get("year"),
                      b.get("description", ""), ", ".join(b.get("subjects", [])), copies, copies))
    with db.conn() as c:
        c.executemany("""INSERT INTO books(title,author,genre,year,description,subjects,copies,available)
                         VALUES(?,?,?,?,?,?,?,?)""", batch)
    return len(batch)
