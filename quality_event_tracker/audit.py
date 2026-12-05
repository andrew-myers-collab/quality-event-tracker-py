"""Audit sidecar FILE.audit.jsonl. Each line holds the hash of the line before it.
This makes edits easy to see. It is not tamper-proof and it is not an electronic signature."""
import hashlib
import json
import os

from .errors import QetError

ZERO = "0" * 64


def _sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode("utf-8")).hexdigest()


def audit_file(store_file):
    return store_file + ".audit.jsonl"


def canonical(obj):
    """Compact JSON with sorted keys, so the hash does not depend on key order."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def line_hash(entry):
    rest = {k: v for k, v in entry.items() if k != "hash"}
    return _sha(str(entry.get("prev")) + canonical(rest))


def _lines(file):
    with open(file, encoding="utf-8") as fh:
        return [ln for ln in fh.read().split("\n") if ln.strip() != ""]


def read_tail(store_file):
    """The seq and hash of the last line, read before a change so a bad file stops the change."""
    file = audit_file(store_file)
    if not os.path.exists(file):
        return {"seq": 0, "hash": ZERO}
    lines = _lines(file)
    if not lines:
        return {"seq": 0, "hash": ZERO}
    try:
        last = json.loads(lines[-1])
        return {"seq": last["seq"], "hash": last["hash"]}
    except (ValueError, KeyError, TypeError) as e:
        raise QetError("QE022", "-", f"audit file {file} last line is not valid JSON: {e}")


def append(store_file, tail, at, cmd, ids):
    with open(store_file, "rb") as fh:
        store_hash = _sha(fh.read())
    entry = {"seq": tail["seq"] + 1, "at": at, "cmd": cmd, "ids": ids, "storeSha256": store_hash, "prev": tail["hash"]}
    entry["hash"] = line_hash(entry)
    with open(audit_file(store_file), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(entry, separators=(",", ":"), ensure_ascii=False) + "\n")
    return entry


def verify(store_file):
    """Return (entries, findings). QE050 chain break, QE051 store changed outside the tool."""
    file = audit_file(store_file)
    if not os.path.exists(file):
        raise QetError("QE021", "-", f"audit file {file} not found")
    lines = _lines(file)
    prev, last = ZERO, None
    for i, text in enumerate(lines):
        seq = i + 1
        try:
            e = json.loads(text)
        except ValueError:
            e = None
        if not isinstance(e, dict) or e.get("seq") != seq or e.get("prev") != prev or e.get("hash") != line_hash(e):
            return len(lines), [{"code": "QE050", "level": "ERROR", "id": "-", "message": f"audit chain breaks at seq {seq}"}]
        prev, last = e["hash"], e
    findings = []
    if last and os.path.exists(store_file):
        with open(store_file, "rb") as fh:
            if _sha(fh.read()) != last.get("storeSha256"):
                findings.append({"code": "QE051", "level": "WARN", "id": "-",
                                 "message": f"store hash differs from audit seq {last['seq']}; the store changed outside the tool"})
    return len(lines), findings
