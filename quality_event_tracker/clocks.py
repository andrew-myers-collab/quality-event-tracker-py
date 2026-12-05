"""Due-date clocks and the OVERDUE / DUE SOON report."""
from functools import cmp_to_key

from .dates import add_days, diff_days, is_date
from .workflow import is_open, is_empty

# Example values. Each site sets its own targets in config.json.
DEFAULT_CONFIG = {
    "targetDays": {
        "NC": {"high": 30, "medium": 45, "low": 60},
        "CAPA": {"high": 60, "medium": 90, "low": 120},
        "COMPLAINT": {"high": 30, "medium": 45, "low": 60},
        "SCAR": {"high": 45, "medium": 60, "low": 90},
    },
    "effectivenessDays": 90,
    "decisionDays": 30,
    "scarResponseDays": 30,
    "scarVerifyDays": 90,
    "scarRepeatCount": 3,
    "scarRepeatDays": 365,
    "audit": False,
}

_NUMBERS = ["effectivenessDays", "decisionDays", "scarResponseDays", "scarVerifyDays", "scarRepeatCount", "scarRepeatDays"]


def merge_config(user):
    u = user if isinstance(user, dict) else {}
    user_days = u.get("targetDays") if isinstance(u.get("targetDays"), dict) else {}
    target = {}
    for t, defaults in DEFAULT_CONFIG["targetDays"].items():
        mine = user_days.get(t) if isinstance(user_days.get(t), dict) else {}
        target[t] = {**defaults, **mine}
    cfg = {"targetDays": target}
    for key in _NUMBERS:
        cfg[key] = DEFAULT_CONFIG[key] if u.get(key) is None else u[key]
    cfg["audit"] = u.get("audit") is True
    return cfg


def due_date(rec, config):
    return add_days(rec["opened"], config["targetDays"][rec["type"]][rec["priority"]])


def clocks(rec, today, config):
    """All clocks of one record on the given day."""
    d = rec.get("data") or {}
    c = {
        "daysOpen": diff_days(rec.get("closed") or today, rec["opened"]),
        "due": rec["due"],
        "daysLeft": diff_days(rec["due"], today),
    }
    if rec["type"] == "COMPLAINT" and is_date(d.get("receivedOn")):
        c["decisionDue"] = add_days(d["receivedOn"], config["decisionDays"])
        c["decisionOverdue"] = is_open(rec["state"]) and is_empty(d.get("reportabilityDecision")) and today > c["decisionDue"]
    if rec["type"] == "CAPA" and is_date(d.get("implementedOn")):
        c["effectDue"] = add_days(d["implementedOn"], config["effectivenessDays"])
        c["effectDaysLeft"] = diff_days(c["effectDue"], today)
    if rec["type"] == "SCAR" and is_date(d.get("issuedOn")):
        c["responseDue"] = add_days(d["issuedOn"], config["scarResponseDays"])
        c["responseDaysLeft"] = diff_days(c["responseDue"], today)
    if rec["type"] == "SCAR" and is_date(d.get("acceptedOn")):
        c["verifyDue"] = add_days(d["acceptedOn"], config["scarVerifyDays"])
        c["verifyDaysLeft"] = diff_days(c["verifyDue"], today)
    return c


def _entry(rec, clock, date, days_left):
    return {"id": rec["id"], "type": rec["type"], "state": rec["state"], "priority": rec["priority"],
            "owner": rec["owner"], "title": rec["title"], "clock": clock, "date": date, "daysLeft": days_left}


def _order(a, b):
    diff = a["daysLeft"] - b["daysLeft"]
    if diff == diff and diff != 0:  # a NaN difference falls through to the id
        return -1 if diff < 0 else 1
    return (a["id"] > b["id"]) - (a["id"] < b["id"])


def overdue_report(records, today, window, config):
    """OVERDUE and DUE SOON lists. A special clock replaces the due clock in its state."""
    overdue, due_soon = [], []
    for rec in records:
        if not is_open(rec["state"]):
            continue
        c = clocks(rec, today, config)
        e = _entry(rec, "due", rec["due"], c["daysLeft"])
        if rec["state"] == "EFFECTIVENESS_CHECK" and c.get("effectDue"):
            e = _entry(rec, "effect", c["effectDue"], c["effectDaysLeft"])
        if rec["type"] == "SCAR" and rec["state"] == "ISSUED" and c.get("responseDue"):
            e = _entry(rec, "response", c["responseDue"], c["responseDaysLeft"])
        if rec["type"] == "SCAR" and rec["state"] == "VERIFICATION" and c.get("verifyDue"):
            e = _entry(rec, "verify", c["verifyDue"], c["verifyDaysLeft"])
        if e["daysLeft"] < 0:
            overdue.append(e)
        elif e["daysLeft"] <= window:
            due_soon.append(e)
        if c.get("decisionOverdue"):
            overdue.append(_entry(rec, "decision", c["decisionDue"], diff_days(c["decisionDue"], today)))
    key = cmp_to_key(_order)
    return {"overdue": sorted(overdue, key=key), "dueSoon": sorted(due_soon, key=key)}
