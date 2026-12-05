"""File-backed store: one JSON file, an atomic write, and an optional config.json."""
import errno
import json
import os

from .clocks import merge_config
from .errors import QetError


def empty_store():
    return {"schema": 1, "next": {"NC": 1, "CAPA": 1, "COMPLAINT": 1}, "records": []}


def dumps(obj):
    """Pretty JSON that matches the original (2-space indent, UTF-8)."""
    return json.dumps(normalize(obj), indent=2, ensure_ascii=False)


def normalize(x):
    """Turn NaN into null and whole floats into ints, as JSON.stringify does."""
    if isinstance(x, float):
        if x != x:
            return None
        return int(x) if x == int(x) else x
    if isinstance(x, dict):
        return {k: normalize(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [normalize(v) for v in x]
    return x


def os_code(e):
    """Name of an OS error, for example ENOENT."""
    return errno.errorcode.get(e.errno, str(e)) if e.errno else str(e)


def read_json(file, what):
    try:
        with open(file, encoding="utf-8", newline="") as fh:
            text = fh.read()
    except OSError as e:
        raise QetError("QE021", "-", f"cannot read {what} {file}: {os_code(e)}")
    except UnicodeDecodeError as e:
        raise QetError("QE022", "-", f"{what} {file} is not valid JSON: {e}")
    try:
        return json.loads(text)
    except ValueError as e:
        raise QetError("QE022", "-", f"{what} {file} is not valid JSON: {e}")


def load_store(file):
    if not os.path.exists(file):
        raise QetError("QE021", "-", f'store {file} not found (run "qet init" first)')
    store = read_json(file, "store")
    ok = (isinstance(store, dict) and store.get("schema") == 1 and not isinstance(store.get("schema"), bool)
          and isinstance(store.get("records"), list) and isinstance(store.get("next"), dict))
    if not ok:
        raise QetError("QE022", "-", f"store {file} is not a schema 1 store")
    return store


def save_store(file, store):
    """Atomic write: write FILE.tmp, then rename over FILE."""
    tmp = file + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(dumps(store) + "\n")
    os.replace(tmp, file)


def init_store(file):
    if os.path.exists(file):
        raise QetError("QE021", "-", f"{file} already exists")
    save_store(file, empty_store())


def load_config(store_file):
    """config.json beside the store is optional. Built-in defaults fill the gaps."""
    file = os.path.join(os.path.dirname(os.path.abspath(store_file)), "config.json")
    return merge_config(read_json(file, "config") if os.path.exists(file) else {})
