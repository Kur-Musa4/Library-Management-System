"""Library Management System - run with:  python main.py"""
import logging
from tkinter import messagebox

from app import ai, db, seed
from app.ui.app import App


def main():
    logging.basicConfig(level=logging.INFO, filename="library_errors.log",
                        format="%(asctime)s %(levelname)s %(message)s")
    db.init()
    loaded = seed.seed_books()
    ai.engine.start()          # loads the AI model in the background
    app = App()
    if loaded == -1:
        messagebox.showwarning("Catalogue is empty",
                               "data/books.json was not found.\nRun  python fetch_books.py  once, then restart.")
    app.mainloop()


if __name__ == "__main__":
    main()
