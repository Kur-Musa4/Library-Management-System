import csv
from xml.sax.saxutils import escape

from . import db, loans, validation
from .loans import today

REPORTS = ["Overdue books", "Fines collected", "Most borrowed books", "Member activity", "Inventory status"]


def _range(start, end):
    return validation.iso_date(start, "From date"), validation.iso_date(end, "To date")


def overdue(**_):
    rows = [(l["id"], l["title"], f"{l['name']} (#{l['member_id']})", l["due_date"], l["days_overdue"],
             f"${l['fine']:.2f}") for l in loans.active_loans(overdue_only=True)]
    return "Overdue Books", ["Loan", "Book", "Member", "Due date", "Days late", "Fine"], rows


def fines_collected(start=None, end=None):
    start, end = _range(start, end)
    sql, args = """SELECT p.id, p.paid_date, m.name, p.amount FROM payments p
                   JOIN members m ON m.id = p.member_id WHERE 1=1""", []
    if start:
        sql += " AND p.paid_date >= ?"; args.append(start)
    if end:
        sql += " AND p.paid_date <= ?"; args.append(end)
    data = db.rows(sql + " ORDER BY p.id", args)
    rows = [(r["id"], r["paid_date"], r["name"], f"${r['amount']:.2f}") for r in data]
    rows.append(("", "", "TOTAL", f"${sum(r['amount'] for r in data):.2f}"))
    return "Fines Collected", ["Payment", "Date", "Member", "Amount"], rows


def most_borrowed(start=None, end=None):
    start, end = _range(start, end)
    sql, args = """SELECT b.id, b.title, b.author, COUNT(*) n FROM loans l
                   JOIN books b ON b.id = l.book_id WHERE 1=1""", []
    if start:
        sql += " AND l.borrow_date >= ?"; args.append(start)
    if end:
        sql += " AND l.borrow_date <= ?"; args.append(end)
    data = db.rows(sql + " GROUP BY b.id ORDER BY n DESC, b.title LIMIT 25", args)
    return "Most Borrowed Books", ["Book ID", "Title", "Author", "Times borrowed"], \
        [(r["id"], r["title"], r["author"], r["n"]) for r in data]


def member_activity(**_):
    bal = loans.balances()
    stats = {r["member_id"]: r for r in db.rows(
        """SELECT member_id, COUNT(*) total, SUM(return_date IS NULL) active, MAX(borrow_date) last
           FROM loans GROUP BY member_id""")}
    overdue_now = {}
    for l in loans.active_loans(overdue_only=True):
        overdue_now[l["member_id"]] = overdue_now.get(l["member_id"], 0) + 1
    rows = []
    for m in db.rows("SELECT * FROM members ORDER BY name"):
        s = stats.get(m["id"])
        rows.append((m["id"], m["name"], s["total"] if s else 0, s["active"] if s else 0,
                     overdue_now.get(m["id"], 0), f"${bal.get(m['id'], {}).get('outstanding', 0):.2f}",
                     s["last"] if s else "-"))
    return "Member Activity", ["ID", "Member", "Total loans", "On loan", "Overdue", "Fines due", "Last borrowed"], rows


def inventory(**_):
    res = {}
    for r in loans.reservations():
        res[r["book_id"]] = res.get(r["book_id"], 0) + 1
    rows = [(b["id"], b["title"], b["author"], b["copies"], b["available"], b["copies"] - b["available"],
             res.get(b["id"], 0)) for b in db.rows("SELECT * FROM books ORDER BY title")]
    return "Inventory Status", ["ID", "Title", "Author", "Copies", "Available", "On loan", "Reserved"], rows


def run(name, start=None, end=None):
    fn = {"Overdue books": overdue, "Fines collected": fines_collected, "Most borrowed books": most_borrowed,
          "Member activity": member_activity, "Inventory status": inventory}[name]
    return fn(start=start, end=end)


def dashboard():
    bal = loans.balances()
    top = db.rows("""SELECT b.title, COUNT(*) n FROM loans l JOIN books b ON b.id = l.book_id
                     GROUP BY b.id ORDER BY n DESC LIMIT 5""")
    return {
        "Book titles": db.row("SELECT COUNT(*) c FROM books")["c"],
        "Total copies": db.row("SELECT COALESCE(SUM(copies),0) c FROM books")["c"],
        "Members": db.row("SELECT COUNT(*) c FROM members WHERE active=1")["c"],
        "On loan": db.row("SELECT COUNT(*) c FROM loans WHERE return_date IS NULL")["c"],
        "Overdue": len(loans.active_loans(overdue_only=True)),
        "Reservations": len(loans.reservations()),
        "Fines due": f"${sum(b['outstanding'] for b in bal.values()):.2f}",
        "Fines collected": f"${db.row('SELECT COALESCE(SUM(amount),0) s FROM payments')['s']:.2f}",
        "_top": [(r["title"], r["n"]) for r in top],
    }


# ------------------------------------------------------------------ export
def export_csv(headers, rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def export_pdf(title, headers, rows, path):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    cell = ParagraphStyle("cell", parent=styles["BodyText"], fontSize=8, leading=10)
    head = ParagraphStyle("head", parent=cell, fontName="Helvetica-Bold", textColor=colors.white)
    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=30, rightMargin=30,
                            topMargin=30, bottomMargin=30, title=title)
    weights = [min(max([len(str(h))] + [len(str(r[i])) for r in rows[:200]]), 40) + 4
               for i, h in enumerate(headers)]
    widths = [doc.width * w / sum(weights) for w in weights]
    data = [[Paragraph(escape(str(h)), head) for h in headers]]
    data += [[Paragraph(escape(str(v)), cell) for v in r] for r in rows]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f6aa5")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f4f8")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#c9d1d9")),
        ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    doc.build([Paragraph(escape(title), styles["Title"]),
               Paragraph(f"Generated {today().isoformat()} - {len(rows)} row(s)", styles["Normal"]),
               Spacer(1, 10), table])


def receipt_pdf(payment_id, path):
    from reportlab.lib.pagesizes import A5
    from reportlab.pdfgen import canvas

    p = db.row("""SELECT p.*, m.name FROM payments p JOIN members m ON m.id = p.member_id
                  WHERE p.id=?""", (payment_id,))
    left = loans.fines_summary(p["member_id"])["outstanding"]
    c = canvas.Canvas(str(path), pagesize=A5)
    w, h = A5
    c.setFont("Helvetica-Bold", 18)
    c.drawString(40, h - 60, "Library - Fine Payment Receipt")
    c.setFont("Helvetica", 12)
    for i, line in enumerate([f"Receipt no: {p['id']}", f"Date: {p['paid_date']}",
                              f"Member: {p['name']} (#{p['member_id']})",
                              f"Amount paid: ${p['amount']:.2f}",
                              f"Remaining balance: ${left:.2f}"]):
        c.drawString(40, h - 110 - 26 * i, line)
    c.drawString(40, h - 280, "Thank you.")
    c.save()
