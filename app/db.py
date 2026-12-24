import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from . import config
from .errors import LibraryError

SCHEMA = """
CREATE TABLE IF NOT EXISTS members(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, email TEXT NOT NULL UNIQUE, phone TEXT,
  join_date TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT NOT NULL UNIQUE COLLATE NOCASE, password_hash BLOB NOT NULL,
  role TEXT NOT NULL CHECK(role IN ('librarian','member')),
  member_id INTEGER REFERENCES members(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS books(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  title TEXT NOT NULL, author TEXT NOT NULL, genre TEXT, year INTEGER,
  description TEXT, subjects TEXT,
  copies INTEGER NOT NULL DEFAULT 1 CHECK(copies >= 0),
  available INTEGER NOT NULL DEFAULT 1 CHECK(available >= 0));
CREATE TABLE IF NOT EXISTS loans(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  book_id INTEGER NOT NULL REFERENCES books(id),
  member_id INTEGER NOT NULL REFERENCES members(id),
  borrow_date TEXT NOT NULL, due_date TEXT NOT NULL, return_date TEXT,
  renewals INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS reservations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  book_id INTEGER NOT NULL REFERENCES books(id) ON DELETE CASCADE,
  member_id INTEGER NOT NULL REFERENCES members(id) ON DELETE CASCADE,
  created TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active');
CREATE TABLE IF NOT EXISTS payments(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  member_id INTEGER NOT NULL REFERENCES members(id),
  amount REAL NOT NULL CHECK(amount > 0), paid_date TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS embeddings(
  book_id INTEGER PRIMARY KEY REFERENCES books(id) ON DELETE CASCADE,
  vec BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS ix_loans_member ON loans(member_id);
CREATE INDEX IF NOT EXISTS ix_loans_book ON loans(book_id);
"""

_path = config.DB_PATH
_conn = None


def connect(path=None):
    c = sqlite3.connect(str(path or _path), check_same_thread=False, timeout=15)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c


def init(path=None):
    """Open the database (creating tables if needed)."""
    global _path, _conn
    if path is not None:
        _path = Path(path)
    _path.parent.mkdir(parents=True, exist_ok=True)
    if _conn is not None:
        _conn.close()
    _conn = connect()
    _conn.executescript(SCHEMA)
    _conn.commit()
    return _conn


def conn():
    return _conn


def rows(sql, args=()):
    return _conn.execute(sql, args).fetchall()


def row(sql, args=()):
    return _conn.execute(sql, args).fetchone()


def run(sql, args=()):
    cur = _conn.execute(sql, args)
    _conn.commit()
    return cur


def backup(dest_dir=None):
    dest_dir = Path(dest_dir or config.BACKUP_DIR)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"library_{datetime.now():%Y%m%d_%H%M%S}.db"
    target = sqlite3.connect(str(dest))
    with target:
        _conn.backup(target)
    target.close()
    return dest


def restore(file):
    """Replace the live database with a backup file. Application should restart afterwards."""
    file = Path(file)
    try:
        test = sqlite3.connect(str(file))
        test.execute("SELECT COUNT(*) FROM books").fetchone()
        test.execute("SELECT COUNT(*) FROM members").fetchone()
        test.close()
    except sqlite3.Error:
        raise LibraryError("The selected file is not a valid library backup.")
    global _conn
    _conn.close()
    shutil.copy2(file, _path)
    _conn = None
