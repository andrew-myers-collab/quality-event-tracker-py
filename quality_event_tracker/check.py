"""Store-wide consistency checks."""
from .attach import attachment_findings
from .clocks import overdue_report
from .scar import scar_findings
from .workflow import STATES


def check_store(store, today, config, base_dir=None):
    """base_dir (optional): the store folder. Without it, the attachment file checks are skipped."""
    findings = []

    def add(code, level, rec_id, message):
        findings.append({"code": code, "level": level, "id": rec_id, "message": message})

    records = store["records"]
    by_id = {r["id"]: r for r in records}
    for r in records:
        d = r.get("data") or {}
        links = r.get("links") or []
        if r["state"] not in STATES.get(r["type"], []):
            add("QE017", "ERROR", r["id"], f"state {r['state']} is not valid for type {r['type']}")
        for lk in links:
            other = by_id.get(lk)
            if other is None:
                add("QE010", "ERROR", r["id"], f"link to missing record {lk}")
            elif r["id"] not in (other.get("links") or []):
                add("QE011", "ERROR", r["id"], f"links to {lk} but {lk} does not link back")
        if r["type"] == "CAPA" and r["state"] == "CLOSED" and d.get("effectiveness") != "effective":
            add("QE014", "ERROR", r["id"], 'CLOSED CAPA has no data.effectiveness = "effective"')
        if r.get("closed") and r["closed"] < r["opened"]:
            add("QE015", "ERROR", r["id"], f"closed {r['closed']} is before opened {r['opened']}")
        early = next((h for h in r.get("history") or [] if h["at"] < r["opened"]), None)
        if early:
            add("QE015", "ERROR", r["id"], f"history date {early['at']} is before opened {r['opened']}")
        if (r["type"] == "COMPLAINT" and r["state"] == "CLOSED" and d.get("decision") == "investigate"
                and not any((by_id.get(lk) or {}).get("type") in ("CAPA", "NC") for lk in links)):
            add("QE016", "WARN", r["id"], "closed complaint marked investigate has no linked CAPA or NC")

    valid = [r for r in records if r["state"] in STATES.get(r["type"], [])]
    for e in overdue_report(valid, today, 0, config)["overdue"]:
        late = -e["daysLeft"]
        if e["clock"] == "decision":
            add("QE012", "WARN", e["id"], f"decision clock overdue: due {e['date']}, data.reportabilityDecision not recorded")
        elif e["clock"] == "response":
            add("QE032", "WARN", e["id"], f"supplier response overdue: due {e['date']}, {late} days late")
        elif e["clock"] == "verify":
            add("QE033", "WARN", e["id"], f"SCAR verification overdue: due {e['date']}, {late} days late")
        else:
            what = "effectiveness check due" if e["clock"] == "effect" else "due"
            add("QE013", "WARN", e["id"], f"overdue: {what} {e['date']}, {late} days late")
    findings.extend(scar_findings(records, today, config))
    if base_dir is not None:
        findings.extend(attachment_findings(records, base_dir))
    return sorted(findings, key=lambda f: (f["code"], f["id"]))
