from tkinter import filedialog

import customtkinter as ctk

from .. import catalog, loans, members, reports
from ..errors import LibraryError
from .widgets import Table, confirm, info, labeled_entry, safe, to_int

LOAN_COLS = [("Loan", 55), ("Book", 280), ("Member", 160), ("Borrowed", 90), ("Due", 90),
             ("Renewed", 70), ("Days late", 70), ("Fine", 70)]


def loan_rows(items):
    rows = [(l["id"], l["title"], f"{l.get('name', '')} (#{l['member_id']})" if "name" in l else "",
             l["borrow_date"], l["due_date"], l["renewals"], l["days_overdue"], f"${l['fine']:.2f}")
            for l in items]
    return rows, ["overdue" if l["days_overdue"] else "" for l in items]


class CirculationPage(ctk.CTkFrame):
    """Librarian desk: borrow, return, renew."""
    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        bar = ctk.CTkFrame(self)
        bar.pack(fill="x", pady=4)
        self.member = labeled_entry(bar, "Member ID", 80)
        self.book = labeled_entry(bar, "Book ID", 80)
        ctk.CTkButton(bar, text="Borrow", width=90, command=self.borrow).pack(side="left", padx=10, pady=8)
        self.member_info = ctk.CTkLabel(bar, text="", text_color="gray")
        self.member_info.pack(side="left", padx=8)
        self.member.bind("<FocusOut>", lambda e: self.show_member())

        flt = ctk.CTkFrame(self, fg_color="transparent")
        flt.pack(fill="x")
        self.text = ctk.CTkEntry(flt, placeholder_text="Filter active loans by book, member name or ID", width=380)
        self.text.pack(side="left")
        self.text.bind("<KeyRelease>", lambda e: self.refresh())
        self.only_overdue = ctk.CTkCheckBox(flt, text="Overdue only", command=self.refresh)
        self.only_overdue.pack(side="left", padx=12)
        ctk.CTkButton(flt, text="Return selected", width=130, command=self.return_book).pack(side="right")
        ctk.CTkButton(flt, text="Renew selected", width=130, fg_color="#2e7d32", hover_color="#1b5e20",
                      command=self.renew).pack(side="right", padx=8)
        self.table = Table(self, LOAN_COLS, height=18)
        self.table.pack(fill="both", expand=True, pady=6)
        self.refresh()

    def refresh(self):
        items = loans.active_loans(text=self.text.get().strip() or None, overdue_only=bool(self.only_overdue.get()))
        self.table.set_rows(*loan_rows(items))

    def show_member(self):
        try:
            m = members.get(int(self.member.get()))
            if m:
                s = loans.fines_summary(m["id"])
                n = len(loans.active_loans(m["id"]))
                self.member_info.configure(text=f"{m['name']} - {n} on loan - fines due ${s['outstanding']:.2f}")
            else:
                self.member_info.configure(text="Member not found")
        except ValueError:
            self.member_info.configure(text="")

    @safe
    def borrow(self):
        mid, bid = to_int(self.member.get(), "Member ID"), to_int(self.book.get(), "Book ID")
        m, b = members.get(mid), catalog.get(bid)
        if not m:
            raise LibraryError(f"Member #{mid} does not exist.")
        if not b:
            raise LibraryError(f"Book #{bid} does not exist.")
        prev = loans.previous_loans(mid, bid)
        if prev:   # "already borrowed before" reminder
            lines = "\n".join(f"  - {p['borrow_date']} -> " + (p["return_date"] or "still on loan") for p in prev)
            if not confirm(f"REMINDER: {m['name']} has already borrowed \"{b['title']}\" before:\n{lines}\n\nBorrow it again?"):
                return
        res = loans.borrow(bid, mid)
        info(f"\"{res['title']}\" lent to {res['member']}.\nDue date: {res['due_date']}")
        self.book.delete(0, "end")
        self.refresh()
        self.show_member()

    @safe
    def return_book(self):
        res = loans.return_book(self.table.selected_id("loan"))
        msg = f"\"{res['title']}\" returned."
        if res["fine"]:
            msg += f"\n\nLate by {res['days_late']} day(s). Fine: ${res['fine']:.2f}\nRecord payment in the Fines tab."
        info(msg)
        self.refresh()
        self.show_member()

    @safe
    def renew(self):
        due = loans.renew(self.table.selected_id("loan"))
        info(f"Renewed. New due date: {due}")
        self.refresh()


class ReservationsPage(ctk.CTkFrame):
    COLS = [("ID", 50), ("Book", 320), ("Member", 160), ("Reserved on", 100), ("Queue", 60), ("Status", 160)]

    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        self.user = user
        self.member_id = user["member_id"] if user["role"] == "member" else None
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=4)
        if self.member_id is None:
            self.m = labeled_entry(bar, "Member ID", 80)
            self.b = labeled_entry(bar, "Book ID", 80)
            ctk.CTkButton(bar, text="Reserve", width=90, command=self.reserve).pack(side="left", padx=10)
        ctk.CTkButton(bar, text="Cancel selected", width=130, fg_color="#b00020", hover_color="#8a001a",
                      command=self.cancel).pack(side="right")
        self.note = ctk.CTkLabel(self, text="Green rows: a copy is ready for pickup.", text_color="gray", anchor="w")
        self.note.pack(fill="x")
        self.table = Table(self, self.COLS, height=18)
        self.table.pack(fill="both", expand=True, pady=6)
        self.refresh()

    def refresh(self):
        items = loans.reservations(self.member_id)
        self.table.set_rows(
            [(r["id"], r["title"], f"{r['name']} (#{r['member_id']})", r["created"], r["position"],
              "READY for pickup" if r["ready"] else "Waiting") for r in items],
            ["ready" if r["ready"] else "" for r in items])

    @safe
    def reserve(self):
        loans.reserve(to_int(self.b.get(), "Book ID"), to_int(self.m.get(), "Member ID"))
        self.refresh()

    @safe
    def cancel(self):
        loans.cancel_reservation(self.table.selected_id("reservation"), self.member_id)
        self.refresh()


class FinesPage(ctk.CTkFrame):
    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        self.member_id = user["member_id"] if user["role"] == "member" else None
        self.is_staff = self.member_id is None
        ctk.CTkLabel(self, text=f"Fine rate: ${loans.config.FINE_PER_DAY:.2f} per overdue day. Borrowing is blocked while fines are unpaid.",
                     text_color="gray", anchor="w").pack(fill="x")
        self.summary = ctk.CTkLabel(self, text="", font=("Segoe UI", 14, "bold"), anchor="w")
        self.summary.pack(fill="x", pady=4)
        if self.is_staff:
            bar = ctk.CTkFrame(self, fg_color="transparent")
            bar.pack(fill="x")
            self.only_due = ctk.CTkCheckBox(bar, text="Only members with a balance", command=self.refresh)
            self.only_due.select()
            self.only_due.pack(side="left")
            self.amount = labeled_entry(bar, "Amount $", 90)
            ctk.CTkButton(bar, text="Record payment", width=140, command=self.pay).pack(side="left", padx=10)
            ctk.CTkButton(bar, text="Fill full balance", width=130, fg_color="gray", command=self.fill).pack(side="left")
            self.table = Table(self, [("ID", 50), ("Member", 260), ("Accrued", 90), ("Paid", 90), ("Outstanding", 100)], height=9)
            self.table.pack(fill="x", pady=6)
            self.table.on_select(self.refresh_history)
        else:
            ctk.CTkLabel(self, text="Fines per loan", anchor="w", font=("Segoe UI", 12, "bold")).pack(fill="x")
            self.table = Table(self, [("Book", 320), ("Due", 90), ("Returned", 90), ("Days late", 80), ("Fine", 80)], height=8)
            self.table.pack(fill="x", pady=4)
        ctk.CTkLabel(self, text="Payment history", anchor="w", font=("Segoe UI", 12, "bold")).pack(fill="x")
        self.history = Table(self, [("Receipt", 70), ("Date", 100), ("Member", 240), ("Amount", 90)], height=8)
        self.history.pack(fill="both", expand=True, pady=4)
        self.refresh()

    def refresh(self):
        if self.is_staff:
            bal = loans.balances()
            rows = []
            for m in members.search(""):
                b = bal.get(m["id"], {"accrued": 0, "paid": 0, "outstanding": 0})
                if self.only_due.get() and b["outstanding"] <= 0:
                    continue
                rows.append((m["id"], m["name"], f"${b['accrued']:.2f}", f"${b['paid']:.2f}", f"${b['outstanding']:.2f}"))
            self.table.set_rows(rows)
            total = sum(b["outstanding"] for b in bal.values())
            self.summary.configure(text=f"Total outstanding fines: ${total:.2f}")
            self.refresh_history()
        else:
            s = loans.fines_summary(self.member_id)
            self.summary.configure(text=f"Accrued ${s['accrued']:.2f}   |   Paid ${s['paid']:.2f}   |   Outstanding ${s['outstanding']:.2f}")
            items = [l for l in loans.history(self.member_id) if l["fine"]]
            self.table.set_rows([(l["title"], l["due_date"], l["return_date"] or "on loan", l["days_overdue"], f"${l['fine']:.2f}") for l in items])
            self.refresh_history()

    def refresh_history(self):
        mid = self.member_id
        if self.is_staff:
            v = self.table.selected()
            mid = int(v[0]) if v else None
        self.history.set_rows([(p["id"], p["paid_date"], p["name"], f"${p['amount']:.2f}") for p in loans.payments(mid)])

    def fill(self):
        v = self.table.selected()
        if v:
            self.amount.delete(0, "end")
            self.amount.insert(0, str(v[4]).replace("$", ""))

    @safe
    def pay(self):
        mid = self.table.selected_id("member")
        pid = loans.pay_fine(mid, self.amount.get())
        self.amount.delete(0, "end")
        self.refresh()
        if confirm("Payment recorded. Save a PDF receipt?"):
            path = filedialog.asksaveasfilename(defaultextension=".pdf", initialfile=f"receipt_{pid}.pdf",
                                                filetypes=[("PDF", "*.pdf")])
            if path:
                reports.receipt_pdf(pid, path)
                info(f"Receipt saved to {path}")
