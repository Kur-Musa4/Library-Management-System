import sqlite3

from . import ai, db, validation
from .errors import LibraryError, ValidationError


def get(book_id):
    return db.row("SELECT * FROM books WHERE id=?", (book_id,))


def genres():
    return [r[0] for r in db.rows(
        "SELECT DISTINCT genre FROM books WHERE genre IS NOT NULL AND genre<>'' ORDER BY genre")]


def add(title, author, genre, year, description, copies):
    d = validation.book(title, author, genre, year, description, copies)
    cur = db.run("""INSERT INTO books(title,author,genre,year,description,subjects,copies,available)
                    VALUES(?,?,?,?,?,?,?,?)""",
                 (d["title"], d["author"], d["genre"], d["year"], d["description"], "",
                  d["copies"], d["copies"]))
    ai.engine.refresh_book(cur.lastrowid)
    return cur.lastrowid


def update(book_id, title, author, genre, year, description, copies):
    old = get(book_id)
    if not old:
        raise LibraryError("Book not found.")
    d = validation.book(title, author, genre, year, description, copies)
    on_loan = old["copies"] - old["available"]
    if d["copies"] < on_loan:
        raise ValidationError(f"{on_loan} copies are currently on loan; copies cannot be lower than that.")
    db.run("""UPDATE books SET title=?, author=?, genre=?, year=?, description=?, copies=?, available=?
              WHERE id=?""",
           (d["title"], d["author"], d["genre"], d["year"], d["description"],
            d["copies"], d["copies"] - on_loan, book_id))
    ai.engine.refresh_book(book_id)


def delete(book_id):
    try:
        db.run("DELETE FROM books WHERE id=?", (book_id,))
    except sqlite3.IntegrityError:
        raise LibraryError("This book has loan history and cannot be deleted. Set its copies to 0 instead.")
    ai.engine.refresh_book(book_id)
