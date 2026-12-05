"""Shared helpers for the tests. This file has no tests of its own."""
import copy
import os
import shutil
import tempfile
import unittest
from io import StringIO

from quality_event_tracker import ops
from quality_event_tracker.cli import main
from quality_event_tracker.clocks import merge_config
from quality_event_tracker.store import empty_store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLES = os.path.join(ROOT, "samples")
GOLDEN = os.path.join(ROOT, "golden")
CFG = merge_config({})


def run_cli(args, env=None):
    """Run the CLI in this process. Return (exit code, stdout, stderr)."""
    out, err = StringIO(), StringIO()
    code = main(args, stdout=out, stderr=err, env=env if env is not None else {})
    return code, out.getvalue(), err.getvalue()


def read_text(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read().replace("\r\n", "\n")


def make(rec_type, **opts):
    """Make one record in a fresh store. Return (store, record)."""
    store = empty_store()
    opened = opts.pop("opened", "2026-01-05")
    base = {"type": rec_type, "title": "Test item DEMO-1001", "owner": "QE Lead", "opened": opened}
    rec = ops.new_record(store, {**base, **opts}, opened, CFG)
    return store, rec


def walk(store, rec_id, steps, today="2026-01-10"):
    """Apply [state, *pairs] steps: set the pairs, then move to the state."""
    for state, *pairs in steps:
        if pairs:
            ops.set_fields(store, rec_id, pairs, today, CFG)
        ops.move(store, rec_id, state, "step", today)
    return ops.find_record(store, rec_id)


class TempDirCase(unittest.TestCase):
    """A test case with a temp folder in self.dir and a store path in self.store."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="qet-test-")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)
        self.store = os.path.join(self.dir, "store.json")

    def use_sample(self, name="qet-store.json"):
        shutil.copyfile(os.path.join(SAMPLES, name), self.store)

    def cli(self, *args, today="2026-03-01"):
        return run_cli([*args, "--store", self.store, "--today", today])


def clone(x):
    return copy.deepcopy(x)
