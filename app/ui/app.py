import customtkinter as ctk

from .. import ai
from .admin import AdminPage, DashboardPage, MembersPage, ReportsPage
from .catalogue import CataloguePage
from .circulation import CirculationPage, FinesPage, ReservationsPage
from .login import LoginFrame
from .member import ForYouPage, MyLoansPage
from .widgets import setup_style

STAFF_TABS = [("Dashboard", DashboardPage), ("Catalogue", CataloguePage), ("Circulation", CirculationPage),
              ("Reservations", ReservationsPage), ("Members", MembersPage), ("Fines", FinesPage),
              ("Reports", ReportsPage), ("Admin", AdminPage)]
MEMBER_TABS = [("Catalogue", CataloguePage), ("My Loans", MyLoansPage), ("Reservations", ReservationsPage),
               ("My Fines", FinesPage), ("For You", ForYouPage)]


class MainFrame(ctk.CTkFrame):
    def __init__(self, master, user, on_logout):
        super().__init__(master)
        head = ctk.CTkFrame(self, fg_color="transparent")
        head.pack(fill="x", padx=12, pady=(8, 0))
        ctk.CTkLabel(head, text="Library Management System", font=("Segoe UI", 18, "bold")).pack(side="left")
        ctk.CTkButton(head, text="Log out", width=80, fg_color="gray", command=on_logout).pack(side="right")
        ctk.CTkLabel(head, text=f"{user['name']} ({user['role']})").pack(side="right", padx=12)
        self.ai_label = ctk.CTkLabel(head, text="AI: loading...", text_color="gray")
        self.ai_label.pack(side="right", padx=12)
        self.poll_ai()

        self.pages = {}
        self.tabs = ctk.CTkTabview(self, command=self.on_tab)
        self.tabs.pack(fill="both", expand=True, padx=10, pady=6)
        for name, cls in (STAFF_TABS if user["role"] == "librarian" else MEMBER_TABS):
            page = cls(self.tabs.add(name), user)
            page.pack(fill="both", expand=True)
            self.pages[name] = page

    def on_tab(self):
        self.pages[self.tabs.get()].refresh()

    def poll_ai(self):
        if ai.engine.ready.is_set():
            self.ai_label.configure(text=f"AI: ready ({ai.engine.backend})", text_color="#2e7d32")
            if "Catalogue" in getattr(self, "pages", {}) and not getattr(self, "_refreshed", False):
                self._refreshed = True
        else:
            self.after(700, self.poll_ai)


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")
        setup_style()
        self.title("Library Management System")
        self.geometry("1240x760")
        self.minsize(1050, 640)
        self.frame = None
        self.show_login()

    def _swap(self, frame):
        if self.frame is not None:
            self.frame.destroy()
        self.frame = frame
        frame.pack(fill="both", expand=True)

    def show_login(self):
        self._swap(LoginFrame(self, lambda user: self._swap(MainFrame(self, user, self.show_login))))
