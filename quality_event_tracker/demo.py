"""One-command demo. It works on a temp copy, so samples/ does not change."""
import os
import shutil
import tempfile
from io import StringIO

from .cli import main

SAMPLES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "samples")


def _run(args):
    sink = StringIO()
    code = main(args, stdout=sink, stderr=sink, env={})
    return code, sink.getvalue().rstrip()


def _extended(out, folder):
    store = os.path.join(folder, "qet-store-scar.json")
    shutil.copyfile(os.path.join(SAMPLES, "qet-store-scar.json"), store)
    base = ["--store", store, "--today", "2026-03-01"]

    def show(title, args):
        code, text = _run([*args, *base])
        out(f"\n== {title} (exit {code})\n{text}")

    show("scar-report", ["scar-report"])
    report = os.path.join(folder, "torque-test-DEMO-1004.txt")
    with open(report, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("Synthetic torque test: 5 of 20 caps below 1.2 Nm\n")
    show("attach a file by reference", ["attach", "SCAR-0002", report, "--note", "Receiving test"])
    with open(report, "a", encoding="utf-8", newline="\n") as fh:
        fh.write("edited later\n")
    code, text = _run(["check", *base])
    changed = "\n".join(ln for ln in text.split("\n") if ln.startswith("QE041"))
    out(f"\n== check after the file changed (exit {code})\n{changed}")
    with open(store + ".lock", "w", encoding="utf-8", newline="\n") as fh:
        fh.write('{"pid": 0}\n')
    show("write while the store is locked", ["set", "SCAR-0003", "problem=Scratches on lid"])
    show("unlock", ["unlock"])
    show("set with --audit", ["set", "SCAR-0003", "problem=Scratches on lid", "issuedOn=2026-03-01", "--audit"])
    show("move with --audit", ["move", "SCAR-0003", "ISSUED", "--audit"])
    show("verify-audit", ["verify-audit"])


def run_demo(out, extended=False):
    """Print the demo summary. Return 0, or 1 when the effectiveness step fails."""
    folder = tempfile.mkdtemp(prefix="qet-demo-")
    try:
        store = os.path.join(folder, "qet-store.json")
        shutil.copyfile(os.path.join(SAMPLES, "qet-store.json"), store)
        base = ["--store", store, "--today", "2026-03-01"]
        out(_run(["overdue", *base])[1])
        code, text = _run(["effect", "CAPA-0003", "--result", "not-effective", "--note",
                           "Seal width drift came back on lot DEMO-L-0042", *base])
        out(text)
        out(_run(["check", *base])[1].split("\n")[-1])
        if extended:
            _extended(out, folder)
        return 1 if code != 0 else 0
    finally:
        shutil.rmtree(folder, ignore_errors=True)
