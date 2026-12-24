import customtkinter as ctk

from .. import ai, loans
from .circulation import LOAN_COLS, loan_rows
from .widgets import Table, info, safe


class MyLoansPage(ctk.CTkFrame):
    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        self.mid = user["member_id"]
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=4)
        ctk.CTkLabel(bar, text="Currently borrowed (red = overdue)", font=("Segoe UI", 13, "bold")).pack(side="left")
        ctk.CTkButton(bar, text="Renew selected", width=130, command=self.renew).pack(side="right")
        self.table = Table(self, [c for c in LOAN_COLS if c[0] != "Member"], height=7)
        self.table.pack(fill="x", pady=4)
        ctk.CTkLabel(self, text="Borrowing history", font=("Segoe UI", 13, "bold"), anchor="w").pack(fill="x", pady=(10, 0))
        self.hist = Table(self, [("Book", 320), ("Author", 180), ("Borrowed", 90), ("Due", 90), ("Returned", 90), ("Fine", 70)], height=10)
        self.hist.pack(fill="both", expand=True, pady=4)
        self.refresh()

    def refresh(self):
        items = loans.active_loans(self.mid)
        rows, tags = loan_rows(items)
        self.table.set_rows([r[:2] + r[3:] for r in rows], tags)
        self.hist.set_rows([(l["title"], l["author"], l["borrow_date"], l["due_date"], l["return_date"] or "on loan",
                             f"${l['fine']:.2f}") for l in loans.history(self.mid)])

    @safe
    def renew(self):
        due = loans.renew(self.table.selected_id("loan"), self.mid)
        info(f"Renewed. New due date: {due}")
        self.refresh()


class ForYouPage(ctk.CTkFrame):
    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        self.mid = user["member_id"]
        self.note = ctk.CTkLabel(self, text="", text_color="gray", anchor="w")
        self.note.pack(fill="x", pady=4)
        self.table = Table(self, [("ID", 50), ("Title", 330), ("Author", 200), ("Genre", 140), ("Available", 80), ("Match", 70)], height=20)
        self.table.pack(fill="both", expand=True)
        self.refresh()

    def refresh(self):
        recs = ai.engine.recommend(self.mid)
        self.note.configure(text="Recommended from the books you have borrowed before." if recs else
                            "Borrow a few books (and wait for the AI to finish loading) to get recommendations.")
        self.table.set_rows([(b["id"], b["title"], b["author"], b["genre"], b["available"], f"{max(0, s) * 100:.0f}%") for b, s in recs])
