<<<<<<< HEAD
# Library Management System

Standalone desktop application (Python + CustomTkinter + SQLite) with offline AI search.

## Features
- 1000-book catalogue (Open Library data), multiple copies per title
- AI semantic search (offline, `all-MiniLM-L6-v2`) + filters (genre, author, year, availability)
- AI book brief (summary, themes, similar books) and personalised recommendations
- Borrow, return, renew (14-day loans, 2 renewals, 5 books per member)
- Overdue tracking, fines of $0.50/day, borrowing blocked while fines are unpaid
- Fine payment recording with PDF receipts
- Reservations / holds with queue positions
- "You already borrowed this book before" reminder (at borrow time and in the catalogue)
- Members with borrowing history; role-based login (librarian / member)
- Dashboard and reports (overdue, fines collected, most borrowed, member activity, inventory) with PDF/CSV export
- Backup / restore, input validation, error handling

## Setup (Windows)
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
python fetch_books.py      # once: downloads ~1000 books from Open Library
python main.py
```
First run: create the administrator (librarian) account. Members can self-register on the login screen.
The AI model (~90 MB) downloads on first run, then works offline. If it cannot be loaded, the app falls back to a basic keyword-style search.

## Tests
```
python -m unittest discover -s tests -t .
```

## Roles
| Librarian | Member |
|---|---|
| Dashboard, catalogue CRUD, borrow/return/renew, reservations, members, fines, reports, backup | Search, AI briefs, reserve, renew own loans, history, own fines, recommendations |

## Configuration
Loan period, renewals, limits and fine rate are in `app/config.py`.
=======
# Library-Management-System
Desktop Library Management System in Python with offline AI semantic search, borrowing, fines, reservations and reports.
>>>>>>> f63b0db553c1aa9682ec744227a5cf38a016fded
