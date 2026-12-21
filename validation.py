"""Shared input validation for the GRC platform (defensive, offline)."""
from datetime import date


def req(value, field):
    value = (value or "").strip() if isinstance(value, str) else value
    if value is None or value == "":
        raise ValueError(f"{field} is required")
    return value


def choice(value, allowed, field):
    if value not in allowed:
        raise ValueError(
            f"{field} must be one of: {', '.join(sorted(allowed))}")
    return value


def valid_date(value, field):
    """Return '' for empty, else a validated ISO date string."""
    value = (value or "").strip()
    if not value:
        return ""
    try:
        date.fromisoformat(value)
    except ValueError:
        raise ValueError(f"{field} must be an ISO date (YYYY-MM-DD)")
    return value


def int_range(value, low, high, field):
    try:
        value = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field} must be an integer")
    if not low <= value <= high:
        raise ValueError(f"{field} must be between {low} and {high}")
    return value


def parse_date(value):
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


PRIORITIES = ("low", "medium", "high", "critical")
