class LibraryError(Exception):
    """Business-rule violation (e.g. unpaid fines, no copies left)."""


class ValidationError(ValueError):
    """Invalid user input."""
