import functools
import logging
import tkinter as tk
from tkinter import messagebox, ttk

import customtkinter as ctk

from ..errors import LibraryError, ValidationError


def setup_style():
    s = ttk.Style()
    s.theme_use("clam")
    s.configure("Treeview", rowheight=26, font=("Segoe UI", 10), background="white",
                fieldbackground="white", borderwidth=0)
    s.configure("Treeview.Heading", font=("Segoe UI", 10, "bold"), background="#e9ecef", relief="flat")
    s.map("Treeview", background=[("selected", "#1f6aa5")], foreground=[("selected", "white")])


def safe(fn):
    """Show friendly dialogs for business/validation errors instead of crashing."""
    @functools.wraps(fn)
    def wrapper(*a, **k):
        try:
            return fn(*a, **k)
        except (ValidationError, LibraryError) as e:
            messagebox.showerror("Cannot complete action", str(e))
        except Exception as e:
            logging.exception("Unexpected error")
            messagebox.showerror("Unexpected error", f"{type(e).__name__}: {e}")
    return wrapper


def info(msg, title="Library"):
    messagebox.showinfo(title, msg)


def confirm(msg, title="Please confirm"):
    return messagebox.askyesno(title, msg)


def to_int(value, label):
    from .. import validation
    return validation.integer(value, label, minimum=1)


class Table(ctk.CTkFrame):
    def __init__(self, master, columns, height=12):
        super().__init__(master, fg_color="transparent")
        self.tree = ttk.Treeview(self, show="headings", height=height, selectmode="browse")
        sb = ttk.Scrollbar(self, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.tag_configure("overdue", foreground="#b00020")
        self.tree.tag_configure("ready", foreground="#0a7d33")
        self.set_columns(columns)

    def set_columns(self, columns):
        self.tree["columns"] = [c[0] for c in columns]
        for name, width in columns:
            self.tree.heading(name, text=name)
            self.tree.column(name, width=width, anchor="w", stretch=True)

    def set_rows(self, rows, tags=None):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(rows):
            self.tree.insert("", "end", values=list(r), tags=(tags[i],) if tags and tags[i] else ())

    def selected(self):
        sel = self.tree.selection()
        return self.tree.item(sel[0])["values"] if sel else None

    def selected_id(self, what="row"):
        v = self.selected()
        if not v:
            raise LibraryError(f"Please select a {what} first.")
        return int(v[0])

    def on_select(self, fn):
        self.tree.bind("<<TreeviewSelect>>", lambda e: fn())


class FormDialog(ctk.CTkToplevel):
    """fields: list of (key, label, kind) with kind in text|password|multiline."""
    def __init__(self, master, title, fields, on_submit, initial=None, width=460):
        super().__init__(master)
        self.title(title)
        self.on_submit = on_submit
        self.widgets = {}
        initial = initial or {}
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(padx=20, pady=16, fill="both", expand=True)
        for key, label, kind in fields:
            ctk.CTkLabel(body, text=label, anchor="w").pack(fill="x", pady=(6, 0))
            if kind == "multiline":
                w = ctk.CTkTextbox(body, height=110, width=width)
                w.insert("1.0", str(initial.get(key, "") or ""))
            else:
                w = ctk.CTkEntry(body, width=width, show="*" if kind == "password" else "")
                w.insert(0, str(initial.get(key, "") if initial.get(key) is not None else ""))
            w.pack(fill="x")
            self.widgets[key] = (w, kind)
        ctk.CTkButton(body, text="Save", command=self.submit).pack(pady=(16, 0))
        self.transient(master.winfo_toplevel())
        self.after(150, self._grab)

    def _grab(self):
        try:
            self.grab_set()
            self.focus_force()
        except tk.TclError:
            pass

    def values(self):
        out = {}
        for k, (w, kind) in self.widgets.items():
            out[k] = w.get("1.0", "end").strip() if kind == "multiline" else w.get().strip()
        return out

    def submit(self):
        try:
            self.on_submit(self.values())
        except (ValidationError, LibraryError) as e:
            messagebox.showerror("Cannot save", str(e), parent=self)
            return
        except Exception as e:
            logging.exception("Unexpected error")
            messagebox.showerror("Unexpected error", f"{type(e).__name__}: {e}", parent=self)
            return
        self.destroy()


def labeled_entry(parent, label, width=120, **kw):
    ctk.CTkLabel(parent, text=label).pack(side="left", padx=(8, 4))
    e = ctk.CTkEntry(parent, width=width, **kw)
    e.pack(side="left")
    return e
