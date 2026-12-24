from tkinter import filedialog
import sys

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

from .. import auth, db, loans, members, reports
from ..errors import LibraryError
from .widgets import FormDialog, Table, confirm, info, labeled_entry, safe


class MembersPage(ctk.CTkFrame):
    COLS = [("ID", 50), ("Name", 190), ("Email", 210), ("Phone", 110), ("Joined", 90),
            ("Active", 55), ("On loan", 65), ("Fines due", 80)]

    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=4)
        self.text = ctk.CTkEntry(bar, placeholder_text="Search by name, email or ID", width=300)
        self.text.pack(side="left")
        self.text.bind("<KeyRelease>", lambda e: self.refresh())
        for label, cmd, color in [("Delete", self.delete, "#b00020"), ("Activate / Deactivate", self.toggle, "gray"),
                                  ("History", self.show_history, "#2e7d32"), ("Edit", self.edit, None), ("Add member", self.add, None)]:
            kw = {"fg_color": color} if color else {}
            ctk.CTkButton(bar, text=label, command=cmd, width=110, **kw).pack(side="right", padx=3)
        self.table = Table(self, self.COLS, height=20)
        self.table.pack(fill="both", expand=True, pady=6)
        self.refresh()

    def refresh(self):
        items = members.search(self.text.get())
        self.table.set_rows([(m["id"], m["name"], m["email"], m["phone"] or "", m["join_date"],
                              "Yes" if m["active"] else "No", m["active_loans"], f"${m['outstanding']:.2f}") for m in items],
                            ["overdue" if m["outstanding"] > 0 else "" for m in items])

    @safe
    def add(self):
        def submit(v):
            members.add(v["name"], v["email"], v["phone"], v["username"], v["password"])
            self.refresh()
        FormDialog(self, "Add member", [("name", "Full name", "text"), ("email", "Email", "text"), ("phone", "Phone (optional)", "text"),
                                        ("username", "Login username (optional)", "text"), ("password", "Login password (optional)", "password")], submit)

    @safe
    def edit(self):
        m = members.get(self.table.selected_id("member"))

        def submit(v):
            members.update(m["id"], v["name"], v["email"], v["phone"])
            self.refresh()
        FormDialog(self, f"Edit member #{m['id']}", [("name", "Full name", "text"), ("email", "Email", "text"), ("phone", "Phone", "text")],
                   submit, initial=dict(m))

    @safe
    def toggle(self):
        m = members.get(self.table.selected_id("member"))
        members.set_active(m["id"], not m["active"])
        self.refresh()

    @safe
    def delete(self):
        mid = self.table.selected_id("member")
        if confirm(f"Delete member #{mid}?"):
            members.delete(mid)
            self.refresh()

    @safe
    def show_history(self):
        m = members.get(self.table.selected_id("member"))
        win = ctk.CTkToplevel(self)
        win.title(f"Borrowing history - {m['name']}")
        win.geometry("760x420")
        t = Table(win, [("Book", 300), ("Borrowed", 90), ("Due", 90), ("Returned", 90), ("Fine", 70)], height=14)
        t.pack(fill="both", expand=True, padx=10, pady=10)
        t.set_rows([(l["title"], l["borrow_date"], l["due_date"], l["return_date"] or "on loan", f"${l['fine']:.2f}")
                    for l in loans.history(m["id"])])
        win.after(150, win.focus_force)


class DashboardPage(ctk.CTkFrame):
    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        self.cards = ctk.CTkFrame(self, fg_color="transparent")
        self.cards.pack(fill="x", pady=6)
        self.fig = Figure(figsize=(7, 3.2), dpi=100)
        self.ax = self.fig.add_subplot(111)
        self.canvas = FigureCanvasTkAgg(self.fig, master=self)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, pady=6)
        self.refresh()

    def refresh(self):
        stats = reports.dashboard()
        for w in self.cards.winfo_children():
            w.destroy()
        keys = [k for k in stats if not k.startswith("_")]
        for i, k in enumerate(keys):
            c = ctk.CTkFrame(self.cards, corner_radius=10)
            c.grid(row=0, column=i, padx=5, sticky="nsew")
            self.cards.grid_columnconfigure(i, weight=1)
            ctk.CTkLabel(c, text=str(stats[k]), font=("Segoe UI", 22, "bold"),
                         text_color="#b00020" if k in ("Overdue", "Fines due") and str(stats[k]) not in ("0", "$0.00") else None).pack(padx=10, pady=(10, 0))
            ctk.CTkLabel(c, text=k, text_color="gray").pack(padx=10, pady=(0, 10))
        self.ax.clear()
        top = stats["_top"]
        if top:
            self.ax.barh([t[:32] for t, _ in reversed(top)], [n for _, n in reversed(top)], color="#1f6aa5")
            self.ax.set_xlabel("Times borrowed")
            self.ax.set_title("Most borrowed books")
            self.ax.xaxis.get_major_locator().set_params(integer=True)
        else:
            self.ax.text(0.5, 0.5, "No loans yet", ha="center", va="center", transform=self.ax.transAxes)
            self.ax.axis("off")
        self.fig.tight_layout()
        self.canvas.draw()


class ReportsPage(ctk.CTkFrame):
    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", pady=4)
        self.name = ctk.CTkOptionMenu(bar, values=reports.REPORTS, width=190)
        self.name.pack(side="left")
        self.start = labeled_entry(bar, "From", 100, placeholder_text="YYYY-MM-DD")
        self.end = labeled_entry(bar, "To", 100, placeholder_text="YYYY-MM-DD")
        ctk.CTkButton(bar, text="Run", width=80, command=self.run).pack(side="left", padx=10)
        ctk.CTkButton(bar, text="Export PDF", width=100, command=lambda: self.export("pdf")).pack(side="right", padx=3)
        ctk.CTkButton(bar, text="Export CSV", width=100, fg_color="gray", command=lambda: self.export("csv")).pack(side="right", padx=3)
        ctk.CTkLabel(self, text="Date range applies to 'Fines collected' and 'Most borrowed books'.", text_color="gray", anchor="w").pack(fill="x")
        self.table = Table(self, [("-", 100)], height=20)
        self.table.pack(fill="both", expand=True, pady=6)
        self.result = None

    def refresh(self):
        pass

    @safe
    def run(self):
        self.result = reports.run(self.name.get(), self.start.get(), self.end.get())
        title, headers, rows = self.result
        self.table.set_columns([(h, max(70, 900 // len(headers))) for h in headers])
        self.table.set_rows(rows)

    @safe
    def export(self, kind):
        if not self.result:
            self.run()
        if not self.result:
            return
        title, headers, rows = self.result
        path = filedialog.asksaveasfilename(defaultextension=f".{kind}", initialfile=title.lower().replace(" ", "_") + f".{kind}",
                                            filetypes=[(kind.upper(), f"*.{kind}")])
        if not path:
            return
        (reports.export_pdf(title, headers, rows, path) if kind == "pdf" else reports.export_csv(headers, rows, path))
        info(f"Saved {len(rows)} row(s) to {path}")


class AdminPage(ctk.CTkFrame):
    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        self.user = user
        box = ctk.CTkFrame(self)
        box.pack(fill="x", pady=8, padx=4)
        ctk.CTkLabel(box, text="Backup & restore", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=14, pady=(10, 2))
        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(anchor="w", padx=14, pady=(0, 12))
        ctk.CTkButton(row, text="Create backup now", command=self.backup).pack(side="left")
        ctk.CTkButton(row, text="Restore from file...", fg_color="#b00020", hover_color="#8a001a", command=self.restore).pack(side="left", padx=8)
        acc = ctk.CTkFrame(self)
        acc.pack(fill="x", pady=8, padx=4)
        ctk.CTkLabel(acc, text="Accounts", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=14, pady=(10, 2))
        row = ctk.CTkFrame(acc, fg_color="transparent")
        row.pack(anchor="w", padx=14, pady=(0, 12))
        ctk.CTkButton(row, text="Create librarian account", command=self.new_librarian).pack(side="left")
        ctk.CTkButton(row, text="Change my password", fg_color="gray", command=self.change_pw).pack(side="left", padx=8)

    def refresh(self):
        pass

    @safe
    def backup(self):
        info(f"Backup saved:\n{db.backup()}")

    @safe
    def restore(self):
        path = filedialog.askopenfilename(filetypes=[("SQLite backup", "*.db")])
        if path and confirm("This replaces ALL current data with the backup and closes the application. Continue?"):
            db.restore(path)
            info("Backup restored. The application will now close; start it again.")
            sys.exit(0)

    @safe
    def new_librarian(self):
        FormDialog(self, "New librarian", [("u", "Username", "text"), ("p", "Password", "password")],
                   lambda v: (auth.create_user(v["u"], v["p"], "librarian"), info("Librarian account created.")))

    @safe
    def change_pw(self):
        FormDialog(self, "Change password", [("p", "New password", "password")],
                   lambda v: (auth.change_password(self.user["id"], v["p"]), info("Password changed.")))
