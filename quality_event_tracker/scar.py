"""Supplier corrective action request (SCAR) rules. The module records requests and clocks.
It does not judge a supplier."""
import math

from .clocks import clocks
from .dates import add_days, diff_days, is_date
from .workflow import is_empty, is_open

# A reissue clears these fields, because the supplier must send a new response.
RESPONSE_FIELDS = ["responseReceivedOn", "supplierRootCause", "supplierAction", "responseDecision", "verificationResult"]


def num(v):
    """Number(v) || 0 of the original, for the values that a person can type."""
    if v is None or isinstance(v, bool):
        return int(bool(v))
    if isinstance(v, (int, float)):
        return 0 if v != v else v
    try:
        x = float(str(v).strip() or 0)
    except ValueError:
        return 0
    if x != x or math.isinf(x):
        return 0
    return int(x) if x == int(x) else x


def missing_for(rec, to, note):
    """Required-field problems for a move of a SCAR to state "to"."""
    d = rec.get("data") or {}
    frm = rec["state"]
    out = []

    def need(key):
        if is_empty(d.get(key)):
            out.append(f"data.{key} is required")

    def need_date(key):
        if not is_date(d.get(key)):
            out.append(f"data.{key} must be a date YYYY-MM-DD")

    if to == "ISSUED" and frm == "OPEN":
        need("supplier"); need("partCode"); need("problem"); need_date("issuedOn")
    if to == "RESPONSE_REVIEW":
        need_date("responseReceivedOn"); need("supplierRootCause"); need("supplierAction")
    if to == "VERIFICATION":
        if d.get("responseDecision") != "accepted":
            out.append('data.responseDecision must be "accepted"')
        need_date("acceptedOn"); need("verificationPlan")
    if to == "ISSUED" and frm == "RESPONSE_REVIEW":
        if d.get("responseDecision") != "rejected":
            out.append('data.responseDecision must be "rejected"')
        if is_empty(note):
            out.append("a reissue needs --note")
    if to == "CLOSED":
        if d.get("verificationResult") != "effective":
            out.append('data.verificationResult must be "effective"')
        need_date("verifiedOn")
    if to == "ISSUED" and frm == "VERIFICATION":
        if d.get("verificationResult") != "not-effective":
            out.append('data.verificationResult must be "not-effective"')
        if is_empty(note):
            out.append("a reissue needs --note")
    return out


def after_move(rec, frm, to, note, today):
    """Reissue rule: a move back to ISSUED logs the round, clears the response, restarts the clock."""
    if to != "ISSUED" or frm == "OPEN":
        return
    d = rec["data"]
    reason = "rejected" if frm == "RESPONSE_REVIEW" else "not-effective"
    hist = d.get("responseHistory") if isinstance(d.get("responseHistory"), list) else []
    d["responseHistory"] = hist + [{"on": today, "reason": reason, "note": note}]
    d["responseRounds"] = num(d.get("responseRounds")) + 1
    for key in RESPONSE_FIELDS:
        d[key] = None
    d["issuedOn"] = today


def scar_findings(records, today, config):
    """QE030, QE031 and QE034. The clock checks QE032 and QE033 are in check.py."""
    out = []
    by_id = {r["id"]: r for r in records}
    scars = [r for r in records if r["type"] == "SCAR"]
    for r in scars:
        d = r.get("data") or {}
        if not any((by_id.get(link) or {}).get("type") in ("NC", "CAPA") for link in r.get("links") or []):
            out.append({"code": "QE030", "level": "WARN", "id": r["id"], "message": "SCAR has no linked NC or CAPA"})
        if r["state"] == "CLOSED" and d.get("verificationResult") != "effective":
            out.append({"code": "QE031", "level": "ERROR", "id": r["id"],
                        "message": 'CLOSED SCAR has no data.verificationResult = "effective"'})
    # Repeat supplier: count SCARs opened in the window [today - scarRepeatDays, today].
    start = add_days(today, -config["scarRepeatDays"])
    by_supplier = {}
    for r in scars:
        s = (r.get("data") or {}).get("supplier")
        if is_empty(s) or r["opened"] < start or r["opened"] > today:
            continue
        by_supplier.setdefault(s, []).append(r)
    for supplier, lst in by_supplier.items():
        if len(lst) < config["scarRepeatCount"]:
            continue
        newest = lst[0]
        for r in lst[1:]:
            if r["opened"] > newest["opened"] or (r["opened"] == newest["opened"] and r["id"] > newest["id"]):
                newest = r
        out.append({"code": "QE034", "level": "WARN", "id": newest["id"],
                    "message": f'supplier "{supplier}" has {len(lst)} SCARs opened in the last {config["scarRepeatDays"]} days'})
    return out


def mean(xs):
    """Mean rounded to one decimal, half up (Math.round of the original)."""
    if not xs:
        return None
    v = math.floor(sum(xs) / len(xs) * 10 + 0.5) / 10
    return int(v) if v == int(v) else v


def scar_report(records, today, config, supplier=None):
    """One summary block per supplier, sorted by supplier name."""
    scars = [r for r in records if r["type"] == "SCAR" and (supplier is None or (r.get("data") or {}).get("supplier") == supplier)]
    groups = {}
    for r in scars:
        s = (r.get("data") or {}).get("supplier")
        groups.setdefault("(none)" if is_empty(s) else s, []).append(r)
    suppliers = []
    for name in sorted(groups):
        lst = groups[name]
        overdue = []
        for r in lst:
            c = clocks(r, today, config)
            if r["state"] == "ISSUED" and c.get("responseDue") and c["responseDaysLeft"] < 0:
                overdue.append(r)
        responded = [r for r in lst if is_date((r.get("data") or {}).get("issuedOn"))
                     and is_date((r.get("data") or {}).get("responseReceivedOn"))]
        closed = [r for r in lst if r["state"] == "CLOSED"]
        suppliers.append({
            "supplier": name,
            "total": len(lst),
            "open": sum(1 for r in lst if is_open(r["state"])),
            "closed": len(closed),
            "cancelled": sum(1 for r in lst if r["state"] == "CANCELLED"),
            "responseOverdue": len(overdue),
            "responseOverdueIds": [r["id"] for r in overdue],
            "reissues": sum(num((r.get("data") or {}).get("responseRounds")) for r in lst),
            "meanDaysToResponse": mean([diff_days(r["data"]["responseReceivedOn"], r["data"]["issuedOn"]) for r in responded]),
            "meanDaysToClose": mean([diff_days(r["closed"], r["opened"]) for r in closed]),
        })
    return {"today": today, "suppliers": suppliers}


def format_scar_report(rep):
    if not rep["suppliers"]:
        return "(no SCAR records)"

    def f(v):
        return "-" if v is None else f"{v:.1f}"

    blocks = []
    for s in rep["suppliers"]:
        ids = f" ({', '.join(s['responseOverdueIds'])})" if s["responseOverdue"] else ""
        blocks.append("\n".join([
            s["supplier"],
            f"  total {s['total']}  open {s['open']}  closed {s['closed']}  cancelled {s['cancelled']}",
            f"  response overdue {s['responseOverdue']}{ids}  reissues {s['reissues']}",
            f"  mean days to response {f(s['meanDaysToResponse'])}  mean days to close {f(s['meanDaysToClose'])}",
        ]))
    return "\n".join(blocks)
