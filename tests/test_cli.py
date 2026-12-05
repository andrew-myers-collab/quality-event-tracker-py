"""CLI: input errors and exit codes, commands, lock, audit, demo."""
import json
import os
import unittest

from quality_event_tracker import audit

from .helpers import TempDirCase, read_text, run_cli


class InputTests(TempDirCase):
    def test_no_command_prints_help_and_exits_2(self):
        code, out, err = run_cli([])
        self.assertEqual((code, out), (2, ""))
        self.assertIn("Usage:", err)

    def test_help_exits_0(self):
        code, out, _ = run_cli(["help"])
        self.assertEqual(code, 0)
        self.assertIn("Exit codes:", out)
        self.assertEqual(run_cli(["check", "--help"])[0], 0)

    def test_unknown_option_and_missing_value(self):
        code, _, err = run_cli(["check", "--bogus"])
        self.assertEqual((code, err), (2, "QE020 -: unknown option --bogus\n"))
        code, _, err = run_cli(["check", "--store"])
        self.assertEqual((code, err), (2, "QE020 -: --store needs a value\n"))

    def test_unknown_command_bad_format_bad_today(self):
        self.assertEqual(run_cli(["frobnicate"])[0], 2)
        self.assertEqual(run_cli(["check", "--format", "xml"])[2], "QE020 -: --format must be text|json\n")
        self.assertEqual(run_cli(["check", "--today", "2026-02-30"])[0], 2)
        self.assertEqual(run_cli(["check"], env={"QET_TODAY": "nope"})[0], 2)

    def test_missing_file_gives_qe021(self):
        code, _, err = self.cli("check")
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("QE021 -: store "), err)
        self.assertEqual(self.cli("set", "NC-0001", "a=b")[0], 2)

    def test_empty_file_and_bad_json_give_qe022(self):
        for text in ["", "{not json", "[]", '{"schema": 2, "records": [], "next": {}}']:
            with open(self.store, "w", encoding="utf-8") as fh:
                fh.write(text)
            code, _, err = self.cli("list")
            self.assertEqual(code, 2, text)
            self.assertTrue(err.startswith("QE022 -: "), err)

    def test_bad_values_give_exit_2(self):
        self.cli("init")
        self.assertEqual(self.cli("overdue", "--window", "-1")[0], 2)
        self.assertEqual(self.cli("overdue", "--window", "x")[0], 2)
        self.assertEqual(self.cli("new", "BOGUS", "--title", "t", "--owner", "o")[0], 2)
        self.assertEqual(self.cli("new", "NC", "--owner", "o")[0], 2)
        self.assertEqual(self.cli("new", "NC", "--title", "t", "--owner", "o", "--priority", "urgent")[0], 2)
        self.assertEqual(self.cli("new")[0], 2)
        self.assertEqual(self.cli("show", "NC-0001")[2], "QE003 NC-0001: no such record\n")

    def test_rule_violation_exits_1_and_keeps_store(self):
        self.cli("init")
        self.cli("new", "NC", "--title", "t", "--owner", "o")
        before = read_text(self.store)
        code, _, err = self.cli("move", "NC-0001", "CLOSED")
        self.assertEqual((code, err), (1, "QE001 NC-0001: OPEN -> CLOSED is not allowed\n"))
        self.assertEqual(read_text(self.store), before)
        self.assertFalse(os.path.exists(self.store + ".lock"))

    def test_init_twice_and_serve_not_ported(self):
        self.assertEqual(self.cli("init")[0], 0)
        self.assertEqual(self.cli("init")[0], 2)
        self.assertEqual(self.cli("serve")[0], 2)


class CommandTests(TempDirCase):
    def test_exit_codes_of_reports(self):
        self.use_sample()
        self.assertEqual(self.cli("overdue")[0], 1)
        self.assertEqual(self.cli("overdue", today="2026-01-01")[0], 0)
        self.assertEqual(self.cli("check")[0], 1)
        self.assertEqual(self.cli("list")[0], 0)

    def test_env_today_is_used(self):
        self.use_sample()
        code, out, _ = run_cli(["overdue", "--store", self.store], env={"QET_TODAY": "2026-03-01"})
        self.assertEqual(code, 1)
        self.assertTrue(out.startswith("OVERDUE (3)"))

    def test_scar_report_exit_code(self):
        self.use_sample("qet-store-scar.json")
        self.assertEqual(self.cli("scar-report")[0], 1)
        self.assertEqual(self.cli("scar-report", "--supplier", "Demo Supplier B")[0], 0)
        code, out, _ = self.cli("scar-report", "--supplier", "Nobody")
        self.assertEqual((code, out), (0, "(no SCAR records)\n"))

    def test_sample_data_command(self):
        target = os.path.join(self.dir, "copy.json")
        code, _, _ = run_cli(["sample-data", "--out", target])
        self.assertEqual(code, 0)
        self.assertEqual(run_cli(["sample-data", "--out", target])[0], 2)  # file exists
        self.assertEqual(read_text(target), read_text(os.path.join(os.path.dirname(__file__), "..", "samples", "qet-store.json")))

    def test_attach_detach_and_unlock_commands(self):
        self.cli("init")
        self.cli("new", "NC", "--title", "t", "--owner", "o")
        note = os.path.join(self.dir, "note.txt")
        with open(note, "w", encoding="utf-8") as fh:
            fh.write("x")
        self.assertEqual(self.cli("attach", "NC-0001", note, "--note", "photo")[0], 0)
        self.assertEqual(self.cli("attach", "NC-0001", note)[0], 2)  # same name
        self.assertEqual(self.cli("attach", "NC-0001", os.path.join(self.dir, "none.txt"))[0], 2)
        self.assertEqual(self.cli("attach", "NC-0009", note)[2], "QE003 NC-0009: no such record\n")
        self.assertEqual(self.cli("detach", "NC-0001", "note.txt")[0], 0)
        self.assertEqual(self.cli("detach", "NC-0001", "note.txt")[0], 2)
        self.assertEqual(self.cli("unlock")[1], f"No lock {self.store}.lock\n")

    def test_lock_blocks_writes_not_reads(self):
        self.cli("init")
        with open(self.store + ".lock", "w", encoding="utf-8") as fh:
            fh.write('{"pid": 0}\n')
        before = read_text(self.store)
        code, _, err = self.cli("new", "NC", "--title", "t", "--owner", "o")
        self.assertEqual(code, 2)
        self.assertTrue(err.startswith("QE023 -: store is locked ("), err)
        self.assertEqual(self.cli("list")[0], 0)
        self.assertEqual(read_text(self.store), before)
        self.assertEqual(self.cli("unlock")[0], 0)
        self.assertFalse(os.path.exists(self.store + ".lock"))
        self.assertEqual(self.cli("new", "NC", "--title", "t", "--owner", "o")[0], 0)

    def test_config_file_changes_due_dates(self):
        self.cli("init")
        with open(os.path.join(self.dir, "config.json"), "w", encoding="utf-8") as fh:
            json.dump({"targetDays": {"NC": {"medium": 10}}}, fh)
        code, out, _ = self.cli("new", "NC", "--title", "t", "--owner", "o", "--format", "json", today="2026-01-01")
        self.assertEqual((code, json.loads(out)["due"]), (0, "2026-01-11"))
        with open(os.path.join(self.dir, "config.json"), "w", encoding="utf-8") as fh:
            fh.write("{bad")
        self.assertEqual(self.cli("overdue")[0], 2)


class AuditTests(TempDirCase):
    def test_chain_detects_edits(self):
        self.use_sample()
        self.assertEqual(self.cli("set", "NC-0001", "lot=A", "--audit")[0], 0)
        self.assertEqual(self.cli("set", "NC-0001", "lot=B", "--audit")[0], 0)
        code, out, _ = self.cli("verify-audit")
        self.assertEqual((code, out), (0, "Audit: 2 entries: ok\n"))
        with open(self.store, "a", encoding="utf-8") as fh:  # edit outside the tool
            fh.write("\n")
        code, out, _ = self.cli("verify-audit")
        self.assertEqual(code, 1)
        self.assertIn("QE051 WARN  -: store hash differs from audit seq 2", out)
        path = audit.audit_file(self.store)
        text = read_text(path).replace('"lot=A"', "x").replace('"cmd":"set"', '"cmd":"mov"', 1)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        code, out, _ = self.cli("verify-audit")
        self.assertEqual((code, out.splitlines()[0]), (1, "QE050 ERROR -: audit chain breaks at seq 1"))

    def test_missing_audit_file_exits_2(self):
        self.use_sample()
        self.assertEqual(self.cli("verify-audit")[0], 2)

    def test_audit_from_config(self):
        self.use_sample()
        with open(os.path.join(self.dir, "config.json"), "w", encoding="utf-8") as fh:
            json.dump({"audit": True}, fh)
        self.cli("set", "NC-0001", "lot=A")
        self.assertEqual(self.cli("verify-audit")[1], "Audit: 1 entry: ok\n")


class DemoTests(unittest.TestCase):
    def test_demo_exits_0_and_prints_summary(self):
        code, out, err = run_cli(["demo"])
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0], "OVERDUE (3)")
        self.assertEqual(lines[-2:], ["Effectiveness: CAPA-0003 not effective -> INVESTIGATION", "Check: 2 ERROR, 4 WARN"])

    def test_extended_demo(self):
        code, out, _ = run_cli(["demo", "--extended"])
        self.assertEqual(code, 0)
        for text in ("== scar-report (exit 1)", "QE041", "== write while the store is locked (exit 2)", "== verify-audit (exit 0)"):
            self.assertIn(text, out)
