"""Borrow, return, renew, fines, payments and reservations."""
from datetime import date, timedelta

from . import config, db, validation
from .errors import LibraryError


def today():
    return date.today()


# ---------------------------------------------------------------- fines
def fine_amount(due_iso, end):
    late = (end - date.fromisoformat(due_iso)).days
    return round(max(0, late) * config.FINE_PER_DAY, 2)


def days_overdue(loan):
    end = date.fromisoformat(loan["return_date"]) if loan["return_date"] else today()
    return max(0, (end - date.fromisoformat(loan["due_date"])).days)


def loan_fine(loan):
    return round(days_overdue(loan) * config.FINE_PER_DAY, 2)


def balances():
    """{member_id: {accrued, paid, outstanding}} for every member with loans or payments."""
    result = {}
    for l in db.rows("SELECT member_id, due_date, return_date FROM loans"):
        result.setdefault(l["member_id"], [0.0, 0.0])[0] += loan_fine(l)
    for p in db.rows("SELECT member_id, SUM(amount) s FROM payments GROUP BY member_id"):
        result.setdefault(p["member_id"], [0.0, 0.0])[1] += p["s"]
    return {m: {"accrued": round(a, 2), "paid": round(p, 2),
                "outstanding": round(max(0.0, a - p), 2)} for m, (a, p) in result.items()}


def fines_summary(member_id):
    return balances().get(member_id, {"accrued": 0.0, "paid": 0.0, "outstanding": 0.0})


def pay_fine(member_id, amount):
    amount = validation.amount(amount)
    outstanding = fines_summary(member_id)["outstanding"]
    if outstanding <= 0:
        raise LibraryError("This member has no outstanding fines.")
    if amount > outstanding + 0.001:
        raise LibraryError(f"Amount exceeds the outstanding balance (${outstanding:.2f}).")
    cur = db.run("INSERT INTO payments(member_id, amount, paid_date) VALUES(?,?,?)",
                 (member_id, amount, today().isoformat()))
    return cur.lastrowid


def payments(member_id=None):
    sql = """SELECT p.id, p.member_id, m.name, p.amount, p.paid_date
             FROM payments p JOIN members m ON m.id = p.member_id"""
    args = ()
    if member_id is not None:
        sql += " WHERE p.member_id=?"
        args = (member_id,)
    return db.rows(sql + " ORDER BY p.id DESC", args)


# ---------------------------------------------------------------- queries
def _decorate(r):
    d = dict(r)
    d["days_overdue"] = days_overdue(d)
    d["fine"] = loan_fine(d)
    return d


def active_loans(member_id=None, overdue_only=False, text=None):
    sql = """SELECT l.*, b.title, b.author, m.name
             FROM loans l JOIN books b ON b.id = l.book_id JOIN members m ON m.id = l.member_id
             WHERE l.return_date IS NULL"""
    args = []
    if member_id is not None:
        sql += " AND l.member_id=?"
        args.append(member_id)
    if text:
        sql += " AND (b.title LIKE ? OR m.name LIKE ? OR CAST(l.member_id AS TEXT)=? OR CAST(l.book_id AS TEXT)=?)"
        args += [f"%{text}%", f"%{text}%", text, text]
    result = [_decorate(r) for r in db.rows(sql + " ORDER BY l.due_date", args)]
    return [l for l in result if l["days_overdue"] > 0] if overdue_only else result


def history(member_id):
    return [_decorate(r) for r in db.rows(
        """SELECT l.*, b.title, b.author FROM loans l JOIN books b ON b.id = l.book_id
           WHERE l.member_id=? ORDER BY l.id DESC""", (member_id,))]


def previous_loans(member_id, book_id):
    """Every earlier loan of this book by this member (returned or still active)."""
    return db.rows("SELECT * FROM loans WHERE member_id=? AND book_id=? ORDER BY id",
                   (member_id, book_id))


def borrowed_book_ids(member_id):
    return {r["book_id"] for r in db.rows("SELECT DISTINCT book_id FROM loans WHERE member_id=?", (member_id,))}


# ---------------------------------------------------------------- circulation
def _ahead_in_queue(c, book_id, member_id):
    mine = c.execute("SELECT id FROM reservations WHERE book_id=? AND member_id=? AND status='active'",
                     (book_id, member_id)).fetchone()
    if mine:
        return c.execute("SELECT COUNT(*) FROM reservations WHERE book_id=? AND status='active' AND id<?",
                         (book_id, mine["id"])).fetchone()[0], mine["id"]
    return c.execute("SELECT COUNT(*) FROM reservations WHERE book_id=? AND status='active'",
                     (book_id,)).fetchone()[0], None


def borrow(book_id, member_id):
    with db.conn() as c:
        member = c.execute("SELECT * FROM members WHERE id=?", (member_id,)).fetchone()
        if not member:
            raise LibraryError(f"Member #{member_id} does not exist.")
        if not member["active"]:
            raise LibraryError("This membership is inactive.")
        book = c.execute("SELECT * FROM books WHERE id=?", (book_id,)).fetchone()
        if not book:
            raise LibraryError(f"Book #{book_id} does not exist.")
        owed = fines_summary(member_id)["outstanding"]
        if owed > 0:
            raise LibraryError(f"{member['name']} has unpaid fines of ${owed:.2f}. Fines must be paid before borrowing.")
        count = c.execute("SELECT COUNT(*) FROM loans WHERE member_id=? AND return_date IS NULL",
                          (member_id,)).fetchone()[0]
        if count >= config.MAX_BOOKS:
            raise LibraryError(f"Borrowing limit reached ({config.MAX_BOOKS} books at a time).")
        if c.execute("SELECT 1 FROM loans WHERE member_id=? AND book_id=? AND return_date IS NULL",
                     (member_id, book_id)).fetchone():
            raise LibraryError("This member already has this book on loan.")
        if book["available"] < 1:
            raise LibraryError("No copies available right now. The member can reserve this book.")
        ahead, res_id = _ahead_in_queue(c, book_id, member_id)
        if book["available"] <= ahead:
            raise LibraryError("The remaining copies are reserved for members ahead in the queue.")
        due = today() + timedelta(days=config.LOAN_DAYS)
        cur = c.execute("INSERT INTO loans(book_id, member_id, borrow_date, due_date) VALUES(?,?,?,?)",
                        (book_id, member_id, today().isoformat(), due.isoformat()))
        c.execute("UPDATE books SET available = available - 1 WHERE id=?", (book_id,))
        if res_id:
            c.execute("UPDATE reservations SET status='fulfilled' WHERE id=?", (res_id,))
        return {"id": cur.lastrowid, "title": book["title"], "member": member["name"],
                "due_date": due.isoformat()}


def return_book(loan_id):
    with db.conn() as c:
        loan = c.execute("""SELECT l.*, b.title FROM loans l JOIN books b ON b.id = l.book_id
                            WHERE l.id=?""", (loan_id,)).fetchone()
        if not loan:
            raise LibraryError(f"Loan #{loan_id} does not exist.")
        if loan["return_date"]:
            raise LibraryError("This book has already been returned.")
        c.execute("UPDATE loans SET return_date=? WHERE id=?", (today().isoformat(), loan_id))
        c.execute("UPDATE books SET available = available + 1 WHERE id=?", (loan["book_id"],))
        late = max(0, (today() - date.fromisoformat(loan["due_date"])).days)
        return {"title": loan["title"], "days_late": late, "fine": round(late * config.FINE_PER_DAY, 2)}


def renew(loan_id, member_id=None):
    with db.conn() as c:
        loan = c.execute("SELECT * FROM loans WHERE id=?", (loan_id,)).fetchone()
        if not loan or loan["return_date"]:
            raise LibraryError("This is not an active loan.")
        if member_id is not None and loan["member_id"] != member_id:
            raise LibraryError("You can only renew your own loans.")
        if loan["renewals"] >= config.MAX_RENEWALS:
            raise LibraryError(f"Renewal limit reached ({config.MAX_RENEWALS} renewals).")
        if today() > date.fromisoformat(loan["due_date"]):
            raise LibraryError("Overdue books cannot be renewed. Return it and pay the fine.")
        owed = fines_summary(loan["member_id"])["outstanding"]
        if owed > 0:
            raise LibraryError(f"Unpaid fines of ${owed:.2f} must be settled before renewing.")
        waiting = c.execute("""SELECT COUNT(*) FROM reservations
                               WHERE book_id=? AND status='active' AND member_id<>?""",
                            (loan["book_id"], loan["member_id"])).fetchone()[0]
        if waiting:
            raise LibraryError("Another member has reserved this book, so it cannot be renewed.")
        new_due = date.fromisoformat(loan["due_date"]) + timedelta(days=config.LOAN_DAYS)
        c.execute("UPDATE loans SET due_date=?, renewals=renewals+1 WHERE id=?",
                  (new_due.isoformat(), loan_id))
        return new_due.isoformat()


# ---------------------------------------------------------------- reservations
def reserve(book_id, member_id):
    with db.conn() as c:
        member = c.execute("SELECT * FROM members WHERE id=?", (member_id,)).fetchone()
        if not member or not member["active"]:
            raise LibraryError("Member not found or inactive.")
        if not c.execute("SELECT 1 FROM books WHERE id=?", (book_id,)).fetchone():
            raise LibraryError(f"Book #{book_id} does not exist.")
        if c.execute("SELECT 1 FROM loans WHERE member_id=? AND book_id=? AND return_date IS NULL",
                     (member_id, book_id)).fetchone():
            raise LibraryError("You already have this book on loan.")
        if c.execute("SELECT 1 FROM reservations WHERE member_id=? AND book_id=? AND status='active'",
                     (member_id, book_id)).fetchone():
            raise LibraryError("This book is already reserved for this member.")
        c.execute("INSERT INTO reservations(book_id, member_id, created) VALUES(?,?,?)",
                  (book_id, member_id, today().isoformat()))


def cancel_reservation(reservation_id, member_id=None):
    r = db.row("SELECT * FROM reservations WHERE id=? AND status='active'", (reservation_id,))
    if not r:
        raise LibraryError("Reservation not found.")
    if member_id is not None and r["member_id"] != member_id:
        raise LibraryError("You can only cancel your own reservations.")
    db.run("UPDATE reservations SET status='cancelled' WHERE id=?", (reservation_id,))


def reservations(member_id=None):
    """Active reservations with queue position; 'ready' means a copy is waiting for pickup."""
    position, result = {}, []
    for r in db.rows("""SELECT r.id, r.book_id, r.member_id, r.created, b.title, b.available, m.name
                        FROM reservations r JOIN books b ON b.id = r.book_id
                        JOIN members m ON m.id = r.member_id
                        WHERE r.status='active' ORDER BY r.id"""):
        position[r["book_id"]] = position.get(r["book_id"], 0) + 1
        d = dict(r)
        d["position"] = position[r["book_id"]]
        d["ready"] = d["position"] <= r["available"]
        if member_id is None or r["member_id"] == member_id:
            result.append(d)
    return result
