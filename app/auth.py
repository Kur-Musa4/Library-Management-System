import bcrypt

from . import db, validation
from .errors import LibraryError


def any_users():
    return db.row("SELECT 1 FROM users LIMIT 1") is not None


def create_user(username, password, role, member_id=None):
    username = validation.username(username)
    password = validation.password(password)
    if db.row("SELECT 1 FROM users WHERE username=?", (username,)):
        raise LibraryError("That username is already taken.")
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt())
    db.run("INSERT INTO users(username, password_hash, role, member_id) VALUES(?,?,?,?)",
           (username, hashed, role, member_id))


def authenticate(username, password):
    r = db.row("""SELECT u.*, m.name AS member_name, m.active AS member_active
                  FROM users u LEFT JOIN members m ON m.id = u.member_id
                  WHERE u.username=?""", ((username or "").strip(),))
    if not r or not bcrypt.checkpw((password or "").encode(), r["password_hash"]):
        raise LibraryError("Invalid username or password.")
    if r["role"] == "member" and not r["member_active"]:
        raise LibraryError("This membership is inactive. Please contact the library.")
    return {"id": r["id"], "username": r["username"], "role": r["role"],
            "member_id": r["member_id"], "name": r["member_name"] or r["username"]}


def change_password(user_id, new_password):
    new_password = validation.password(new_password)
    db.run("UPDATE users SET password_hash=? WHERE id=?",
           (bcrypt.hashpw(new_password.encode(), bcrypt.gensalt()), user_id))
