"""Attachments by reference. The tool keeps a path and a SHA-256 hash. It does not copy the file."""
import hashlib
import os

from .errors import QetError, usage
from .ops import find_record
from .store import os_code

MAX_BYTES = 50 * 1024 * 1024


def sha256_file(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def file_info(file, base_dir):
    """Read one file and return what the store keeps. "path" is relative to base_dir, with "/"."""
    try:
        st = os.stat(file)
    except OSError as e:
        raise QetError("QE021", "-", f"cannot read attachment {file}: {os_code(e)}")
    if not os.path.isfile(file):
        raise QetError("QE021", "-", f"{file} is not a file")
    if st.st_size > MAX_BYTES:
        raise usage(f"{file} is {st.st_size} bytes; the limit is {MAX_BYTES} bytes (50 MB)")
    try:
        rel = os.path.relpath(os.path.abspath(file), os.path.abspath(base_dir)).replace(os.sep, "/")
    except ValueError:  # other drive on Windows
        rel = os.path.abspath(file).replace(os.sep, "/")
    return {"name": os.path.basename(file), "path": rel, "sha256": sha256_file(file), "bytes": st.st_size}


def _list(rec):
    a = rec["data"].get("attachments")
    return a if isinstance(a, list) else []


def attach(store, rec_id, info, note, today):
    rec = find_record(store, rec_id)
    if any(a["name"] == info["name"] for a in _list(rec)):
        raise usage(f'attachment "{info["name"]}" already exists', rec_id)
    rec["data"]["attachments"] = _list(rec) + [{**info, "addedOn": today}]
    tail = f": {note}" if note else ""
    rec["history"].append({"at": today, "from": rec["state"], "to": rec["state"], "note": f"attached {info['name']}{tail}"})
    return rec


def detach(store, rec_id, name, today):
    rec = find_record(store, rec_id)
    if not any(a["name"] == name for a in _list(rec)):
        raise usage(f'no attachment named "{name}"', rec_id)
    rec["data"]["attachments"] = [a for a in _list(rec) if a["name"] != name]
    rec["history"].append({"at": today, "from": rec["state"], "to": rec["state"], "note": f"detached {name}"})
    return rec


def attachment_findings(records, base_dir):
    """QE040 missing file, QE041 hash differs. Paths resolve from base_dir (the store folder)."""
    out = []
    for r in records:
        for a in _list({"data": r.get("data") or {}}):
            file = os.path.abspath(os.path.join(base_dir, str(a["path"])))
            if not os.path.exists(file):
                out.append({"code": "QE040", "level": "WARN", "id": r["id"],
                            "message": f"attached file {a['name']} is missing ({a['path']})"})
            elif sha256_file(file) != a.get("sha256"):
                out.append({"code": "QE041", "level": "ERROR", "id": r["id"],
                            "message": f"attached file {a['name']} changed: SHA-256 differs from the stored hash"})
    return out
