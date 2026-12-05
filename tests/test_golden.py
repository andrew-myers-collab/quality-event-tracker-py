"""Golden tests: the port gives the same output as the original on the same inputs."""
import json
import os
import shutil

from quality_event_tracker.sample import build_sample_store, build_scar_sample_store
from quality_event_tracker.store import dumps

from .helpers import GOLDEN, SAMPLES, TempDirCase, read_text, run_cli


class GoldenCase(TempDirCase):
    def check_case(self, name):
        folder = os.path.join(GOLDEN, name)
        shutil.copyfile(os.path.join(folder, "store.json"), self.store)
        with open(os.path.join(folder, "expected.json"), encoding="utf-8") as fh:
            expected = json.load(fh)
        for i, step in enumerate(expected["steps"]):
            args = [a.replace("{store}", self.store) for a in step["args"]]
            code, out, err = run_cli(args)
            label = f"{name} step {i}: {' '.join(step['args'][:3])}"
            self.assertEqual(code, step["exit"], label + " exit code")
            self.assertEqual(out, step["stdout"], label + " stdout")
            self.assertEqual(err.replace(self.dir, "<DIR>"), step["stderr"], label + " stderr")
        for produced, golden in expected["files"].items():
            self.assertEqual(read_text(os.path.join(self.dir, produced)), read_text(os.path.join(folder, golden)), produced)
        self.assertFalse(os.path.exists(self.store + ".lock"))

    def test_golden_clean(self):
        self.check_case("clean")

    def test_golden_defects(self):
        self.check_case("defects")

    def test_golden_edge_scar(self):
        self.check_case("edge")

    def test_golden_mutations(self):
        self.check_case("mutate")

    def test_golden_audit_chain(self):
        self.check_case("audit")

    def test_sample_generator_matches_original_file(self):
        self.assertEqual(dumps(build_sample_store()) + "\n", read_text(os.path.join(SAMPLES, "qet-store.json")))

    def test_scar_sample_generator_matches_original_file(self):
        self.assertEqual(dumps(build_scar_sample_store()) + "\n", read_text(os.path.join(SAMPLES, "qet-store-scar.json")))
