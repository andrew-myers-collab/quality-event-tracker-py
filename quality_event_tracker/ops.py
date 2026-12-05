"""Record operations. Each one checks first and changes the store only when all checks pass."""
from . import scar
from .clocks import due_date
from .dates import is_date
from .errors import QetError, usage
from .workflow import FINAL, PREFIX, PRIORITIES, STATES, TYPES, is_allowed, is_empty, missing_for

TOP_LEVEL = ["title", "owner", "priority"]
MANAGED = ["id", "type", "state", "history", "opened", "due", "closed", "links"]


def find_record(store, rec_id):
    for r in store["records"]:
        if r["id"] == rec_id:
            return r
    raise QetError("QE003", rec_id, "no such record")


def add_history(rec, today, frm, to, note):
    rec["history"].append({"at": today, "from": frm, "to": to, "note": note or ""})


def new_record(store, opts, today, config):
    rec_type = opts.get("type")
    title, owner = opts.get("title"), opts.get("owner")
    priority = opts.get("priority") if opts.get("priority") is not None else "medium"
    opened = opts.get("opened") if opts.get("opened") is not None else today
    link_id = opts.get("link")
    if rec_type not in TYPES:
        raise usage("type must be one of " + "|".join(TYPES))
    if is_empty(title):
        raise usage("--title is required")
    if is_empty(owner):
        raise usage("--owner is required")
    if priority not in PRIORITIES:
        raise usage("--priority must be one of " + "|".join(PRIORITIES))
    if not is_date(opened):
        raise usage("--opened must be a date YYYY-MM-DD")
    if opened > today:
        raise usage(f"--opened {opened} is after today {today}")
    other = find_record(store, link_id) if link_id else None

    n = store["next"].get(rec_type) or 1
    rec_id = f"{PREFIX[rec_type]}-{n:04d}"
    rec = {"id": rec_id, "type": rec_type, "title": title, "owner": owner, "priority": priority,
           "state": "OPEN", "opened": opened, "due": None, "closed": None, "links": [], "data": {}, "history": []}
    rec["due"] = due_date(rec, config)
    add_history(rec, today, None, "OPEN", f"created; linked {other['id']}" if other else "created")
    if other:
        rec["links"].append(other["id"])
        if rec_id not in other["links"]:
            other["links"].append(rec_id)
            add_history(other, today, other["state"], other["state"], f"linked {rec_id}")
    store["records"].append(rec)
    store["next"][rec_type] = n + 1
    return rec


def set_fields(store, rec_id, pairs, today, config):
    """pairs: list of "field=value". An empty value clears the field (null)."""
    rec = find_record(store, rec_id)
    if not pairs:
        raise usage("set needs at least one field=value", rec_id)
    changes = []
    for p in pairs:
        i = p.find("=")
        if i < 1:
            raise usage(f'bad pair "{p}", use field=value', rec_id)
        key = p[:i]
        value = None if p[i + 1:] == "" else p[i + 1:]
        if key in MANAGED:
            raise usage(f'field "{key}" is managed by the tool and cannot be set', rec_id)
        if key == "priority" and value not in PRIORITIES:
            raise usage("priority must be one of " + "|".join(PRIORITIES), rec_id)
        if key in ("title", "owner") and is_empty(value):
            raise usage(f"{key} cannot be empty", rec_id)
        changes.append((key, value))
    for key, value in changes:
        if key in TOP_LEVEL:
            rec[key] = value
        else:
            rec["data"][key] = value
    if any(k == "priority" for k, _ in changes):
        rec["due"] = due_date(rec, config)
    add_history(rec, today, rec["state"], rec["state"], "set " + ", ".join(f"{k}={'' if v is None else v}" for k, v in changes))
    return rec


def move(store, rec_id, to, note, today):
    rec = find_record(store, rec_id)
    if not is_allowed(rec["type"], rec["state"], to):
        why = "is not allowed" if to in STATES.get(rec["type"], []) else f"is not a {rec['type']} state"
        raise QetError("QE001", rec_id, f"{rec['state']} -> {to} {why}")
    missing = missing_for(rec, to, note)
    if missing:
        raise QetError("QE002", rec_id, f"{rec['state']} -> {to}: " + "; ".join(missing))
    frm = rec["state"]
    rec["state"] = to
    if to in FINAL:
        rec["closed"] = today
    if rec["type"] == "SCAR":
        scar.after_move(rec, frm, to, note, today)
    add_history(rec, today, frm, to, note)
    return rec


def link(store, id_a, id_b, today):
    a = find_record(store, id_a)
    b = find_record(store, id_b)
    if a["id"] == b["id"]:
        raise usage("a record cannot link to itself", id_a)
    if b["id"] in a["links"] and a["id"] in b["links"]:
        raise usage(f"already linked to {b['id']}", id_a)
    for x, y in ((a, b), (b, a)):
        if y["id"] not in x["links"]:
            x["links"].append(y["id"])
            add_history(x, today, x["state"], x["state"], f"linked {y['id']}")
    return [a, b]


def effect(store, rec_id, result, note, today):
    """Record an effectiveness check result on a CAPA."""
    rec = find_record(store, rec_id)
    if rec["type"] != "CAPA" or rec["state"] != "EFFECTIVENESS_CHECK":
        raise QetError("QE001", rec_id, f"effect needs a CAPA in EFFECTIVENESS_CHECK (record is {rec['type']} in {rec['state']})")
    if result not in ("effective", "not-effective"):
        raise usage("--result must be effective|not-effective", rec_id)
    if is_empty(note):
        raise usage("effect needs --note", rec_id)
    frm = rec["state"]
    if result == "effective":
        rec["data"]["effectiveness"] = "effective"
        rec["state"] = "CLOSED"
        rec["closed"] = today
    else:
        hist = rec["data"].get("effectivenessHistory")
        rec["data"]["effectivenessHistory"] = (hist if isinstance(hist, list) else []) + [{"on": today, "note": note}]
        rec["data"]["rootCause"] = None
        rec["state"] = "INVESTIGATION"
    add_history(rec, today, frm, rec["state"], f"effectiveness {result}: {note}")
    return rec
