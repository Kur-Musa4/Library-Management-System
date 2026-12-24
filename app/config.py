from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "library.db"
BOOKS_JSON = DATA_DIR / "books.json"
BACKUP_DIR = BASE_DIR / "backups"

LOAN_DAYS = 14
MAX_RENEWALS = 2
MAX_BOOKS = 5
FINE_PER_DAY = 0.50          # USD per overdue day
MODEL_NAME = "all-MiniLM-L6-v2"
