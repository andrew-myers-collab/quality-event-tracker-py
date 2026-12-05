"""Date math and clocks."""
import math
import unittest

from quality_event_tracker import ops
from quality_event_tracker.clocks import clocks, merge_config, overdue_report
from quality_event_tracker.dates import add_days, diff_days, is_date

from .helpers import CFG, make, walk


class DateTests(unittest.TestCase):
    def test_valid_and_invalid_dates(self):
        self.assertTrue(is_date("2028-02-29"))
        for bad in ["2027-02-29", "2026-13-01", "26-01-01", "2026-1-1", "", None, 20260101, "0050-01-01"]:
            self.assertFalse(is_date(bad), bad)

    def test_add_and_diff_days(self):
        self.assertEqual(add_days("2026-01-31", 1), "2026-02-01")
        self.assertEqual(add_days("2026-03-01", -1), "2026-02-28")
        self.assertEqual(diff_days("2026-03-01", "2026-02-01"), 28)
        self.assertTrue(math.isnan(diff_days("bad", "2026-02-01")))
        self.assertIsNone(add_days("bad", 1))


class ClockTests(unittest.TestCase):
    def test_due_uses_target_days_and_priority(self):
        for pr, days in [("high", 30), ("medium", 45), ("low", 60)]:
            _, rec = make("NC", priority=pr, opened="2026-01-01")
            self.assertEqual(rec["due"], add_days("2026-01-01", days))

    def test_priority_change_recalculates_due(self):
        store, rec = make("CAPA", opened="2026-01-01")
        self.assertEqual(rec["due"], "2026-04-01")
        ops.set_fields(store, rec["id"], ["priority=high"], "2026-01-02", CFG)
        self.assertEqual(rec["due"], "2026-03-02")

    def test_overdue_boundary(self):
        _, rec = make("NC", priority="high", opened="2026-01-01")  # due 2026-01-31
        self.assertEqual(overdue_report([rec], "2026-01-31", 14, CFG)["overdue"], [])
        late = overdue_report([rec], "2026-02-01", 14, CFG)["overdue"]
        self.assertEqual([(e["id"], e["daysLeft"]) for e in late], [("NC-0001", -1)])

    def test_due_soon_window(self):
        _, rec = make("NC", priority="high", opened="2026-01-01")
        self.assertEqual(len(overdue_report([rec], "2026-01-17", 14, CFG)["dueSoon"]), 1)
        self.assertEqual(len(overdue_report([rec], "2026-01-16", 14, CFG)["dueSoon"]), 0)

    def test_closed_records_are_not_reported(self):
        store, rec = make("NC", opened="2026-01-01")
        ops.move(store, rec["id"], "CANCELLED", "x", "2026-01-02")
        rep = overdue_report(store["records"], "2027-01-01", 14, CFG)
        self.assertEqual((rep["overdue"], rep["dueSoon"]), ([], []))

    def test_complaint_decision_clock(self):
        store, rec = make("COMPLAINT", opened="2026-01-01")
        ops.set_fields(store, rec["id"], ["receivedOn=2026-01-01"], "2026-01-01", CFG)
        self.assertFalse(clocks(rec, "2026-01-31", CFG)["decisionOverdue"])
        self.assertTrue(clocks(rec, "2026-02-01", CFG)["decisionOverdue"])
        ops.set_fields(store, rec["id"], ["reportabilityDecision=no"], "2026-01-02", CFG)
        self.assertFalse(clocks(rec, "2026-02-01", CFG)["decisionOverdue"])

    def test_effectiveness_clock_replaces_due(self):
        store, rec = make("CAPA", opened="2025-06-01")
        walk(store, rec["id"], [["INVESTIGATION"], ["ACTION_PLAN", "rootCause=a"], ["IMPLEMENTATION", "actions=b"],
                               ["EFFECTIVENESS_CHECK", "implementedOn=2026-01-01"]])
        e = overdue_report([rec], "2026-04-02", 14, CFG)["overdue"][0]
        self.assertEqual((e["clock"], e["date"], e["daysLeft"]), ("effect", "2026-04-01", -1))

    def test_sort_order_is_days_left_then_id(self):
        store, a = make("NC", priority="high", opened="2026-01-01")
        b = ops.new_record(store, {"type": "NC", "title": "t", "owner": "o", "priority": "high", "opened": "2026-01-01"}, "2026-01-01", CFG)
        c = ops.new_record(store, {"type": "NC", "title": "t", "owner": "o", "priority": "low", "opened": "2026-01-01"}, "2026-01-01", CFG)
        recs = [c, b, a]
        ids = [e["id"] for e in overdue_report(recs, "2026-03-05", 0, CFG)["overdue"]]
        self.assertEqual(ids, ["NC-0001", "NC-0002", "NC-0003"])

    def test_config_merge_fills_gaps(self):
        cfg = merge_config({"targetDays": {"NC": {"high": 5}}, "decisionDays": 7})
        self.assertEqual(cfg["targetDays"]["NC"], {"high": 5, "medium": 45, "low": 60})
        self.assertEqual((cfg["decisionDays"], cfg["effectivenessDays"], cfg["audit"]), (7, 90, False))
        self.assertEqual(merge_config("junk")["scarRepeatCount"], 3)
