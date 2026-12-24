import customtkinter as ctk

from .. import auth, members
from ..errors import LibraryError
from .widgets import safe


class LoginFrame(ctk.CTkFrame):
    def __init__(self, master, on_login):
        super().__init__(master)
        self.on_login = on_login
        self.mode = "setup" if not auth.any_users() else "login"
        self.box = ctk.CTkFrame(self, corner_radius=12)
        self.box.place(relx=0.5, rely=0.5, anchor="center")
        self.render()

    def render(self):
        for w in self.box.winfo_children():
            w.destroy()
        titles = {"setup": "Create administrator account", "login": "Sign in", "register": "Member registration"}
        ctk.CTkLabel(self.box, text="Library Management System", font=("Segoe UI", 22, "bold")).pack(padx=40, pady=(28, 2))
        ctk.CTkLabel(self.box, text=titles[self.mode], font=("Segoe UI", 13)).pack(pady=(0, 14))
        self.f = {}
        fields = []
        if self.mode == "register":
            fields += [("name", "Full name", ""), ("email", "Email", ""), ("phone", "Phone (optional)", "")]
        fields += [("username", "Username", ""), ("password", "Password", "*")]
        if self.mode == "setup":
            fields.append(("confirm", "Confirm password", "*"))
        for key, ph, show in fields:
            e = ctk.CTkEntry(self.box, placeholder_text=ph, width=300, show=show)
            e.pack(pady=5, padx=40)
            e.bind("<Return>", lambda _e: self.submit())
            self.f[key] = e
        label = {"setup": "Create account", "login": "Sign in", "register": "Register"}[self.mode]
        ctk.CTkButton(self.box, text=label, width=300, command=self.submit).pack(pady=(12, 6))
        if self.mode == "login":
            ctk.CTkButton(self.box, text="New member? Register", width=300, fg_color="transparent",
                          text_color=("#1f6aa5", "#6fb1e6"), hover=False,
                          command=lambda: self.switch("register")).pack(pady=(0, 24))
        elif self.mode == "register":
            ctk.CTkButton(self.box, text="Back to sign in", width=300, fg_color="transparent",
                          text_color=("#1f6aa5", "#6fb1e6"), hover=False,
                          command=lambda: self.switch("login")).pack(pady=(0, 24))
        else:
            ctk.CTkLabel(self.box, text="First run: this account becomes the librarian/admin.",
                         text_color="gray").pack(pady=(0, 24))

    def switch(self, mode):
        self.mode = mode
        self.render()

    def val(self, k):
        return self.f[k].get().strip() if k not in ("password", "confirm") else self.f[k].get()

    @safe
    def submit(self):
        if self.mode == "setup":
            if self.val("password") != self.val("confirm"):
                raise LibraryError("Passwords do not match.")
            auth.create_user(self.val("username"), self.val("password"), "librarian")
        elif self.mode == "register":
            members.add(self.val("name"), self.val("email"), self.val("phone"),
                        self.val("username"), self.val("password"))
        user = auth.authenticate(self.val("username"), self.val("password"))
        self.on_login(user)
