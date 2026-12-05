"""Check rules QE010 to QE017, QE030 to QE034, QE040, QE041 and the SCAR rules."""
import os
import unittest

from quality_event_tracker import attach, ops
from quality_event_tracker.check import check_store
from quality_event_tracker.errors import QetError
from quality_event_tracker.scar import mean, num, scar_report

from .helpers import CFG, TempDirCase, make, walk

ISSUE = ["supplier=Demo Supplier A", "partCode=DEMO-1004", "problem=Torque low", "issuedOn=2026-01-15"]
RESPOND = ["responseReceivedOn=2026-01-30", "supplierRootCause=Worn tool", "supplierAction=Replace tool"]
ACCEPT = ["responseDecision=accepted", "acceptedOn=2026-03-01", "verificationPlan=Check 3 lots"]
VERIFY = ["verificationResult=effective", "verifiedOn=2026-04-01"]


def codes(store, today, base=None):
    return [(f["code"], f["id"]) for f in check_store(store, today, CFG, base)]


def scar_in(state):
    store, rec = make("SCAR", opened="2026-01-10")
    steps = [["ISSUED", *ISSUE], ["RESPONSE_REVIEW", *RESPOND], ["VERIFICATION", *ACCEPT], ["CLOSED", *VERIFY]]
    for to, *pairs in steps:
        if rec["state"] == state:
            break
        walk(store, rec["id"], [[to, *pairs]], "2026-01-15")
    return store, rec


class CheckRuleTests(unittest.TestCase):
    def test_clean_store_has_no_findings(self):
        store, _ = make("NC")
        self.assertEqual(codes(store, "2026-01-06"), [])

    def test_qe010_missing_link_and_qe011_one_way(self):
        store, a = make("NC")
        b = ops.new_record(store, {"type": "CAPA", "title": "t", "owner": "o", "opened": "2026-01-05"}, "2026-01-05", CFG)
        a["links"].append("CAPA-0099")
        b["links"].append("NC-0001")
        self.assertEqual(codes(store, "2026-01-06"), [("QE010", "NC-0001"), ("QE011", "CAPA-0001")])

    def test_qe013_overdue_and_not_overdue(self):
        store, rec = make("NC", priority="high", opened="2026-01-01")
        self.assertEqual(codes(store, "2026-01-31"), [])
        f = check_store(store, "2026-02-02", CFG)[0]
        self.assertEqual((f["code"], f["message"]), ("QE013", "overdue: due 2026-01-31, 2 days late"))

    def test_qe012_decision_clock(self):
        store, rec = make("COMPLAINT", opened="2026-01-01")
        ops.set_fields(store, rec["id"], ["receivedOn=2026-01-01"], "2026-01-01", CFG)
        self.assertNotIn("QE012", [c for c, _ in codes(store, "2026-01-31")])
        self.assertIn("QE012", [c for c, _ in codes(store, "2026-02-01")])

    def test_qe014_closed_capa_without_effectiveness(self):
        store, rec = make("CAPA")
        rec["state"] = "CLOSED"
        self.assertEqual(codes(store, "2026-01-06"), [("QE014", "CAPA-0001")])
        rec["data"]["effectiveness"] = "effective"
        self.assertEqual(codes(store, "2026-01-06"), [])

    def test_qe015_dates_before_opened(self):
        store, rec = make("NC", opened="2026-01-05")
        rec["closed"] = "2026-01-01"
        rec["history"][0]["at"] = "2026-01-02"
        self.assertEqual([c for c, _ in codes(store, "2026-01-06")], ["QE015", "QE015"])

    def test_qe016_investigate_without_link(self):
        store, rec = make("COMPLAINT")
        rec.update(state="CLOSED", closed="2026-01-06")
        rec["data"]["decision"] = "investigate"
        self.assertEqual(codes(store, "2026-01-07"), [("QE016", "CMP-0001")])
        rec["data"]["decision"] = "no-investigation"
        self.assertEqual(codes(store, "2026-01-07"), [])

    def test_qe017_bad_state_skips_clock_check(self):
        store, rec = make("NC", priority="high", opened="2026-01-01")
        rec["state"] = "ISSUED"
        self.assertEqual(codes(store, "2026-06-01"), [("QE017", "NC-0001")])

    def test_qe030_and_qe031(self):
        store, rec = make("SCAR", opened="2026-01-10")
        self.assertEqual(codes(store, "2026-01-11"), [("QE030", "SCAR-0001")])
        rec["state"] = "CLOSED"
        self.assertEqual(codes(store, "2026-01-11"), [("QE030", "SCAR-0001"), ("QE031", "SCAR-0001")])

    def test_qe032_response_overdue_replaces_qe013(self):
        store, rec = scar_in("ISSUED")  # issuedOn 2026-01-15, response due 2026-02-14
        self.assertNotIn("QE032", [c for c, _ in codes(store, "2026-02-14")])
        found = codes(store, "2026-02-15")
        self.assertIn(("QE032", "SCAR-0001"), found)
        self.assertNotIn("QE013", [c for c, _ in found])

    def test_qe033_verification_overdue(self):
        store, rec = scar_in("VERIFICATION")  # acceptedOn 2026-03-01, verify due 2026-05-30
        self.assertNotIn("QE033", [c for c, _ in codes(store, "2026-05-30")])
        self.assertIn("QE033", [c for c, _ in codes(store, "2026-05-31")])

    def test_qe034_repeat_supplier(self):
        store, _ = make("SCAR", opened="2026-01-01")
        for day in ("2026-01-02", "2026-01-03"):
            ops.new_record(store, {"type": "SCAR", "title": "t", "owner": "o", "opened": day}, day, CFG)
        for r in store["records"]:
            r["data"]["supplier"] = "Demo Supplier Z"
        self.assertEqual([c for c in codes(store, "2026-02-01") if c[0] == "QE034"], [("QE034", "SCAR-0003")])
        store["records"][0]["data"]["supplier"] = "Demo Supplier Y"
        self.assertEqual([c for c in codes(store, "2026-02-01") if c[0] == "QE034"], [])
        store["records"][0]["data"]["supplier"] = "Demo Supplier Z"
        self.assertEqual([c for c in codes(store, "2027-01-02") if c[0] == "QE034"], [])  # 2026-01-01 leaves the window

    def test_findings_sorted_by_code_then_id(self):
        store, a = make("NC")
        a["links"] += ["NC-0098", "NC-0099"]
        self.assertEqual([m for _, m in [(f["code"], f["message"]) for f in check_store(store, "2026-01-06", CFG)]],
                         ["link to missing record NC-0098", "link to missing record NC-0099"])


class ScarFlowTests(unittest.TestCase):
    def fails(self, store, to, note=None):
        with self.assertRaises(QetError) as cm:
            ops.move(store, "SCAR-0001", to, note, "2026-02-01")
        self.assertEqual(cm.exception.code, "QE002")
        return cm.exception.message

    def test_issue_needs_fields(self):
        store, _ = make("SCAR")
        msg = self.fails(store, "ISSUED")
        for key in ("supplier", "partCode", "problem"):
            self.assertIn(f"data.{key} is required", msg)
        self.assertIn("data.issuedOn must be a date YYYY-MM-DD", msg)

    def test_reissue_after_rejection(self):
        store, rec = scar_in("RESPONSE_REVIEW")
        self.assertIn('data.responseDecision must be "rejected"', self.fails(store, "ISSUED", "n"))
        ops.set_fields(store, "SCAR-0001", ["responseDecision=rejected"], "2026-02-01", CFG)
        self.assertIn("a reissue needs --note", self.fails(store, "ISSUED"))
        due = rec["due"]
        ops.move(store, "SCAR-0001", "ISSUED", "Not shown by data", "2026-02-01")
        d = rec["data"]
        self.assertEqual((d["responseRounds"], d["issuedOn"], d["supplierRootCause"], rec["due"]), (1, "2026-02-01", None, due))
        self.assertEqual(d["responseHistory"], [{"on": "2026-02-01", "reason": "rejected", "note": "Not shown by data"}])

    def test_reissue_after_not_effective(self):
        store, rec = scar_in("VERIFICATION")
        ops.set_fields(store, "SCAR-0001", ["verificationResult=not-effective"], "2026-04-01", CFG)
        ops.move(store, "SCAR-0001", "ISSUED", "Burrs again", "2026-04-02")
        self.assertEqual(rec["data"]["responseHistory"][0]["reason"], "not-effective")
        self.assertEqual(rec["data"]["issuedOn"], "2026-04-02")

    def test_close_needs_effective_and_date(self):
        store, rec = scar_in("VERIFICATION")
        msg = self.fails(store, "CLOSED")
        self.assertIn('data.verificationResult must be "effective"', msg)
        self.assertIn("data.verifiedOn must be a date", msg)

    def test_report_numbers(self):
        store, rec = scar_in("CLOSED")
        rec["closed"] = "2026-04-01"
        rep = scar_report(store["records"], "2026-04-02", CFG)
        s = rep["suppliers"][0]
        self.assertEqual((s["total"], s["closed"], s["open"], s["meanDaysToResponse"], s["meanDaysToClose"]), (1, 1, 0, 15, 81))
        self.assertEqual(scar_report(store["records"], "2026-04-02", CFG, "Nobody")["suppliers"], [])

    def test_helpers(self):
        self.assertEqual([mean([1, 2]), mean([]), mean([10, 10])], [1.5, None, 10])
        self.assertEqual(mean([0.25 / 0.1]), 2.5)
        self.assertEqual([num("3"), num("x"), num(None), num(" 2 ")], [3, 0, 0, 2])


class AttachCheckTests(TempDirCase):
    def test_qe040_missing_and_qe041_changed(self):
        store, rec = make("NC")
        report = os.path.join(self.dir, "log.txt")
        with open(report, "w", encoding="utf-8", newline="\n") as fh:
            fh.write("one\n")
        info = attach.file_info(report, self.dir)
        self.assertEqual((info["name"], info["path"], info["bytes"]), ("log.txt", "log.txt", 4))
        attach.attach(store, rec["id"], info, "photo", "2026-01-06")
        self.assertEqual(rec["history"][-1]["note"], "attached log.txt: photo")
        self.assertEqual(codes(store, "2026-01-06", self.dir), [])
        with open(report, "a", encoding="utf-8", newline="\n") as fh:
            fh.write("two\n")
        self.assertEqual(codes(store, "2026-01-06", self.dir), [("QE041", "NC-0001")])
        os.remove(report)
        self.assertEqual(codes(store, "2026-01-06", self.dir), [("QE040", "NC-0001")])
        self.assertEqual(codes(store, "2026-01-06"), [])  # no base folder: file checks are skipped

    def test_duplicate_and_detach(self):
        store, rec = make("NC")
        info = {"name": "a.txt", "path": "a.txt", "sha256": "0", "bytes": 1}
        attach.attach(store, rec["id"], info, None, "2026-01-06")
        with self.assertRaises(QetError):
            attach.attach(store, rec["id"], info, None, "2026-01-06")
        attach.detach(store, rec["id"], "a.txt", "2026-01-07")
        self.assertEqual(rec["data"]["attachments"], [])
        with self.assertRaises(QetError):
            attach.detach(store, rec["id"], "a.txt", "2026-01-07")
