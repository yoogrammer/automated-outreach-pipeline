"""Validation helpers for outreach services."""

import re

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def is_valid_email(email: str) -> bool:
    """Return True if the provided value is a valid email address."""
    if not isinstance(email, str):
        return False

    candidate = email.strip()
    return bool(EMAIL_PATTERN.fullmatch(candidate))
