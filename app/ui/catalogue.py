import customtkinter as ctk

from .. import ai, catalog, loans, validation
from .widgets import FormDialog, Table, confirm, info, labeled_entry, safe

BASE_COLS = [("ID", 50), ("Title", 300), ("Author", 180), ("Genre", 130), ("Year", 55), ("Copies", 70)]


class CataloguePage(ctk.CTkFrame):
    def __init__(self, master, user):
        super().__init__(master, fg_color="transparent")
        self.user = user
        self.is_member = user["role"] == "member"
        self.read_before = set()

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", pady=(4, 2))
        self.query = ctk.CTkEntry(top, placeholder_text="AI search: describe what you want, e.g. 'a wizard saves a kingdom'")
        self.query.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.query.bind("<Return>", lambda e: self.search())
        ctk.CTkButton(top, text="Search", width=90, command=self.search).pack(side="left")
        ctk.CTkButton(top, text="Clear", width=70, fg_color="gray", command=self.clear).pack(side="left", padx=(6, 0))

        flt = ctk.CTkFrame(self, fg_color="transparent")
        flt.pack(fill="x", pady=2)
        ctk.CTkLabel(flt, text="Genre").pack(side="left", padx=(0, 4))
        self.genre = ctk.CTkOptionMenu(flt, values=["All"], width=170)
        self.genre.pack(side="left")
        self.author = labeled_entry(flt, "Author", 150)
        self.year_from = labeled_entry(flt, "Year from", 70)
        self.year_to = labeled_entry(flt, "to", 70)
        self.avail = ctk.CTkCheckBox(flt, text="Available only")
        self.avail.pack(side="left", padx=14)
        self.status = ctk.CTkLabel(self, text="", anchor="w", text_color="gray")
        self.status.pack(fill="x")

        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)
        cols = BASE_COLS + ([("Read before", 90)] if self.is_member else [])
        self.table = Table(body, cols, height=16)
        self.table.pack(side="left", fill="both", expand=True)
        self.table.on_select(self.show_detail)
        side = ctk.CTkFrame(body, width=330)
        side.pack(side="right", fill="y", padx=(10, 0))
        side.pack_propagate(False)
        ctk.CTkLabel(side, text="Book brief (AI)", font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=10, pady=(8, 2))
        self.detail = ctk.CTkTextbox(side, wrap="word", width=310)
        self.detail.pack(fill="both", expand=True, padx=8, pady=4)
        self.detail.configure(state="disabled")
        if self.is_member:
            ctk.CTkButton(side, text="Reserve this book", command=self.reserve).pack(pady=8)
        else:
            row = ctk.CTkFrame(side, fg_color="transparent")
            row.pack(pady=8)
            ctk.CTkButton(row, text="Add", width=70, command=self.add).pack(side="left", padx=3)
            ctk.CTkButton(row, text="Edit", width=70, command=self.edit).pack(side="left", padx=3)
            ctk.CTkButton(row, text="Delete", width=70, fg_color="#b00020", hover_color="#8a001a",
                          command=self.delete).pack(side="left", padx=3)
        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self):
        self.genre.configure(values=["All"] + catalog.genres())
        if self.is_member:
            self.read_before = loans.borrowed_book_ids(self.user["member_id"])
        self.search()

    def clear(self):
        self.query.delete(0, "end")
        self.author.delete(0, "end")
        self.year_from.delete(0, "end")
        self.year_to.delete(0, "end")
        self.genre.set("All")
        self.avail.deselect()
        self.search()

    @safe
    def search(self):
        g = self.genre.get()
        hits, semantic = ai.engine.search(
            self.query.get(), genre=None if g == "All" else g, author=self.author.get().strip() or None,
            year_from=validation.integer(self.year_from.get(), "Year from", required=False),
            year_to=validation.integer(self.year_to.get(), "Year to", required=False),
            available_only=bool(self.avail.get()))
        rows = []
        for b, _ in hits:
            r = [b["id"], b["title"], b["author"], b["genre"], b["year"] or "", f"{b['available']}/{b['copies']}"]
            if self.is_member:
                r.append("Yes" if b["id"] in self.read_before else "")
            rows.append(r)
        self.table.set_rows(rows)
        q = self.query.get().strip()
        mode = "AI semantic search" if semantic else ("keyword search (AI still loading)" if q else "browse")
        self.status.configure(text=f"{len(rows)} book(s) - {mode}")
        self._set_detail("Select a book to see its AI brief.")

    def _set_detail(self, text):
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", text)
        self.detail.configure(state="disabled")

    @safe
    def show_detail(self):
        v = self.table.selected()
        if not v:
            return
        bid = int(v[0])
        text = ai.engine.brief(bid)
        if self.is_member:
            prev = loans.previous_loans(self.user["member_id"], bid)
            if prev:
                lines = [f"  - borrowed {p['borrow_date']}, " + (f"returned {p['return_date']}" if p["return_date"] else "still on loan")
                         for p in prev]
                text = "REMINDER: you have already borrowed this book before.\n" + "\n".join(lines) + "\n\n" + text
        self._set_detail(text)

    @safe
    def reserve(self):
        bid = self.table.selected_id("book")
        loans.reserve(bid, self.user["member_id"])
        info("Book reserved. Check the Reservations tab for your queue position.")

    # ------------------------------------------------------------------ librarian CRUD
    FIELDS = [("title", "Title", "text"), ("author", "Author", "text"), ("genre", "Genre", "text"),
              ("year", "Year", "text"), ("description", "Description", "multiline"), ("copies", "Copies", "text")]

    @safe
    def add(self):
        def submit(v):
            catalog.add(v["title"], v["author"], v["genre"], v["year"], v["description"], v["copies"])
            self.refresh()
        FormDialog(self, "Add book", self.FIELDS, submit, initial={"copies": 1})

    @safe
    def edit(self):
        b = catalog.get(self.table.selected_id("book"))

        def submit(v):
            catalog.update(b["id"], v["title"], v["author"], v["genre"], v["year"], v["description"], v["copies"])
            self.refresh()
        FormDialog(self, f"Edit book #{b['id']}", self.FIELDS, submit, initial=dict(b))

    @safe
    def delete(self):
        bid = self.table.selected_id("book")
        if confirm(f"Delete book #{bid} permanently?"):
            catalog.delete(bid)
            self.refresh()
