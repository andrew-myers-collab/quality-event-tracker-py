"""Calendar-day math on YYYY-MM-DD strings. No time of day."""
import re
from datetime import date, timedelta

_FORM = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def parse_date(s):
    """Return a date object, or None when s is not a real calendar date."""
    if not isinstance(s, str) or not _FORM.fullmatch(s):
        return None
    y, m, d = int(s[:4]), int(s[5:7]), int(s[8:])
    if y < 100:  # the original refuses years 0000 to 0099
        return None
    try:
        return date(y, m, d)
    except ValueError:
        return None


def is_date(s):
    return parse_date(s) is not None


def add_days(s, n):
    d = parse_date(s)
    if d is None:
        return None
    try:
        return (d + timedelta(days=n)).isoformat()
    except OverflowError:
        return None


def diff_days(a, b):
    """Return a - b in days, or NaN when a date is not valid."""
    da, db = parse_date(a), parse_date(b)
    if da is None or db is None:
        return float("nan")
    return (da - db).days
