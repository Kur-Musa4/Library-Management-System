import re
from datetime import date

from .errors import ValidationError

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^[0-9+()\-\s]{6,20}$")
USER_RE = re.compile(r"^[A-Za-z0-9_.-]{3,30}$")


def text(value, label, required=True, max_len=200):
    value = (value or "").strip()
    if required and not value:
        raise ValidationError(f"{label} is required.")
    if len(value) > max_len:
        raise ValidationError(f"{label} must be at most {max_len} characters.")
    return value


def integer(value, label, minimum=None, maximum=None, required=True):
    value = str(value if value is not None else "").strip()
    if not value:
        if required:
            raise ValidationError(f"{label} is required.")
        return None
    try:
        number = int(value)
    except ValueError:
        raise ValidationError(f"{label} must be a whole number.")
    if minimum is not None and number < minimum:
        raise ValidationError(f"{label} must be at least {minimum}.")
    if maximum is not None and number > maximum:
        raise ValidationError(f"{label} must be at most {maximum}.")
    return number


def member(name, email, phone):
    name = text(name, "Name", max_len=100)
    email = text(email, "Email", max_len=120).lower()
    if not EMAIL_RE.match(email):
        raise ValidationError("Email address is not valid.")
    phone = text(phone, "Phone", required=False, max_len=20)
    if phone and not PHONE_RE.match(phone):
        raise ValidationError("Phone may contain digits, spaces, + ( ) - only (6-20 chars).")
    return {"name": name, "email": email, "phone": phone}


def username(value):
    value = text(value, "Username", max_len=30)
    if not USER_RE.match(value):
        raise ValidationError("Username: 3-30 letters, digits, _ . - only.")
    return value


def password(value):
    value = value or ""
    if len(value) < 6:
        raise ValidationError("Password must be at least 6 characters.")
    if len(value.encode()) > 72:
        raise ValidationError("Password is too long (max 72 bytes).")
    return value


def book(title, author, genre, year, description, copies):
    return {
        "title": text(title, "Title"),
        "author": text(author, "Author", max_len=150),
        "genre": text(genre, "Genre", required=False, max_len=60),
        "year": integer(year, "Year", 0, date.today().year + 1, required=False),
        "description": text(description, "Description", required=False, max_len=5000),
        "copies": integer(copies, "Copies", 0, 999),
    }


def amount(value):
    try:
        number = round(float(str(value).strip().replace("$", "")), 2)
    except ValueError:
        raise ValidationError("Amount must be a number.")
    if number <= 0:
        raise ValidationError("Amount must be greater than zero.")
    return number


def iso_date(value, label, required=False):
    value = (value or "").strip()
    if not value:
        if required:
            raise ValidationError(f"{label} is required.")
        return None
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        raise ValidationError(f"{label} must be a date in YYYY-MM-DD format.")
