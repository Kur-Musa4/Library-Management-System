import sqlite3

from . import auth, db, loans, validation
from .errors import LibraryError


def get(member_id):
    return db.row("SELECT * FROM members WHERE id=?", (member_id,))


def add(name, email, phone="", username=None, password=None):
    data = validation.member(name, email, phone)
    wants_login = bool((username or "").strip() or password)
    if wants_login:
        username, password = validation.username(username), validation.password(password)
        if db.row("SELECT 1 FROM users WHERE username=?", (username,)):
            raise LibraryError("That username is already taken.")
    try:
        cur = db.run("INSERT INTO members(name,email,phone,join_date) VALUES(?,?,?,?)",
                     (data["name"], data["email"], data["phone"], loans.today().isoformat()))
    except sqlite3.IntegrityError:
        raise LibraryError("A member with this email already exists.")
    member_id = cur.lastrowid
    if wants_login:
        auth.create_user(username, password, "member", member_id)
    return member_id


def update(member_id, name, email, phone):
    data = validation.member(name, email, phone)
    try:
        db.run("UPDATE members SET name=?, email=?, phone=? WHERE id=?",
               (data["name"], data["email"], data["phone"], member_id))
    except sqlite3.IntegrityError:
        raise LibraryError("Another member already uses this email.")


def set_active(member_id, active):
    db.run("UPDATE members SET active=? WHERE id=?", (1 if active else 0, member_id))


def delete(member_id):
    if db.row("SELECT 1 FROM loans WHERE member_id=? LIMIT 1", (member_id,)):
        raise LibraryError("This member has loan history and cannot be deleted. Deactivate the membership instead.")
    if db.row("SELECT 1 FROM payments WHERE member_id=? LIMIT 1", (member_id,)):
        raise LibraryError("This member has payment records and cannot be deleted. Deactivate instead.")
    db.run("DELETE FROM members WHERE id=?", (member_id,))


def search(text=""):
    text = (text or "").strip()
    sql, args = "SELECT * FROM members", ()
    if text:
        sql += " WHERE name LIKE ? OR email LIKE ? OR CAST(id AS TEXT)=?"
        args = (f"%{text}%", f"%{text}%", text)
    bal = loans.balances()
    active = {r["member_id"]: r["n"] for r in db.rows(
        "SELECT member_id, COUNT(*) n FROM loans WHERE return_date IS NULL GROUP BY member_id")}
    out = []
    for r in db.rows(sql + " ORDER BY name", args):
        d = dict(r)
        d["active_loans"] = active.get(r["id"], 0)
        d["outstanding"] = bal.get(r["id"], {}).get("outstanding", 0.0)
        out.append(d)
    return out
