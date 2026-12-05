"""Workflow rules: QE001 (transition) and QE002 (required fields)."""
import unittest

from quality_event_tracker import ops
from quality_event_tracker.errors import QetError

from .helpers import CFG, make, walk


class TransitionTests(unittest.TestCase):
    def fails(self, store, rec_id, to, code, note=None):
        with self.assertRaises(QetError) as cm:
            ops.move(store, rec_id, to, note, "2026-01-10")
        self.assertEqual((cm.exception.code, cm.exception.exit), (code, 1))
        return cm.exception.message

    def test_qe001_skip_step(self):
        store, rec = make("NC")
        self.assertEqual(self.fails(store, rec["id"], "CLOSED", "QE001"), "OPEN -> CLOSED is not allowed")
        self.assertEqual(rec["state"], "OPEN")
        self.assertEqual(len(rec["history"]), 1)

    def test_qe001_state_of_other_type(self):
        store, rec = make("NC")
        self.assertEqual(self.fails(store, rec["id"], "INVESTIGATION", "QE001"), "OPEN -> INVESTIGATION is not a NC state")

    def test_qe001_final_state_is_final(self):
        store, rec = make("NC")
        ops.move(store, rec["id"], "CANCELLED", "x", "2026-01-10")
        self.fails(store, rec["id"], "REVIEW", "QE001")

    def test_nc_happy_path_and_no_action_close(self):
        store, rec = make("NC")
        walk(store, rec["id"], [["REVIEW"], ["DISPOSITION", "disposition=scrap"], ["CLOSED"]])
        self.assertEqual((rec["state"], rec["closed"]), ("CLOSED", "2026-01-10"))
        store, rec = make("NC")
        walk(store, rec["id"], [["REVIEW"], ["CLOSED", "disposition=no-action"]])
        self.assertEqual(rec["state"], "CLOSED")

    def test_qe002_nc_fields(self):
        store, rec = make("NC")
        walk(store, rec["id"], [["REVIEW"]])
        self.assertIn("data.disposition must be one of use-as-is|rework|scrap|return", self.fails(store, rec["id"], "DISPOSITION", "QE002"))
        ops.set_fields(store, rec["id"], ["disposition=rework"], "2026-01-10", CFG)
        self.assertIn("needs data.disposition = no-action", self.fails(store, rec["id"], "CLOSED", "QE002"))

    def test_qe002_capa_fields(self):
        store, rec = make("CAPA")
        walk(store, rec["id"], [["INVESTIGATION"]])
        self.assertIn("data.rootCause is required", self.fails(store, rec["id"], "ACTION_PLAN", "QE002"))
        walk(store, rec["id"], [["ACTION_PLAN", "rootCause=x"]])
        self.assertIn("data.actions is required", self.fails(store, rec["id"], "IMPLEMENTATION", "QE002"))
        walk(store, rec["id"], [["IMPLEMENTATION", "actions=y"]])
        self.assertIn("data.implementedOn must be a date", self.fails(store, rec["id"], "EFFECTIVENESS_CHECK", "QE002"))
        ops.set_fields(store, rec["id"], ["implementedOn=2026-02-30"], "2026-01-10", CFG)
        self.fails(store, rec["id"], "EFFECTIVENESS_CHECK", "QE002")  # not a real date

    def test_qe002_complaint_fields(self):
        store, rec = make("COMPLAINT")
        self.assertIn("data.receivedOn must be a date", self.fails(store, rec["id"], "EVALUATION", "QE002"))
        walk(store, rec["id"], [["EVALUATION", "receivedOn=2026-01-05"]])
        msg = self.fails(store, rec["id"], "INVESTIGATION", "QE002")
        self.assertIn("data.decision must be one of investigate|no-investigation", msg)
        self.assertIn("data.reportabilityDecision must be yes|no (a user decision)", msg)
        ops.set_fields(store, rec["id"], ["decision=no-investigation", "reportabilityDecision=no"], "2026-01-10", CFG)
        self.assertIn("needs data.noInvestigationReason", self.fails(store, rec["id"], "CLOSED", "QE002"))
        ops.set_fields(store, rec["id"], ["noInvestigationReason=Out of scope"], "2026-01-10", CFG)
        ops.move(store, rec["id"], "CLOSED", None, "2026-01-10")
        self.assertEqual(rec["state"], "CLOSED")

    def test_cancel_needs_note(self):
        store, rec = make("CAPA")
        self.assertEqual(self.fails(store, rec["id"], "CANCELLED", "QE002"), "OPEN -> CANCELLED: CANCELLED needs --note")
        ops.move(store, rec["id"], "CANCELLED", "duplicate", "2026-01-10")
        self.assertEqual(rec["closed"], "2026-01-10")

    def test_capa_close_needs_effectiveness(self):
        store, rec = make("CAPA")
        walk(store, rec["id"], [["INVESTIGATION"], ["ACTION_PLAN", "rootCause=a"], ["IMPLEMENTATION", "actions=b"],
                               ["EFFECTIVENESS_CHECK", "implementedOn=2026-01-08"]])
        self.assertIn('data.effectiveness must be "effective"', self.fails(store, rec["id"], "CLOSED", "QE002"))

    def test_effect_commands(self):
        store, rec = make("CAPA")
        with self.assertRaises(QetError) as cm:
            ops.effect(store, rec["id"], "effective", "x", "2026-01-10")
        self.assertEqual(cm.exception.code, "QE001")
        walk(store, rec["id"], [["INVESTIGATION"], ["ACTION_PLAN", "rootCause=a"], ["IMPLEMENTATION", "actions=b"],
                               ["EFFECTIVENESS_CHECK", "implementedOn=2026-01-08"]])
        for result, note in [("maybe", "x"), ("effective", "")]:
            with self.assertRaises(QetError) as cm:
                ops.effect(store, rec["id"], result, note, "2026-01-10")
            self.assertEqual((cm.exception.code, cm.exception.exit), ("QE020", 2))
        due = rec["due"]
        ops.effect(store, rec["id"], "not-effective", "Came back", "2026-01-11")
        self.assertEqual((rec["state"], rec["data"]["rootCause"], rec["due"]), ("INVESTIGATION", None, due))
        self.assertEqual(rec["data"]["effectivenessHistory"], [{"on": "2026-01-11", "note": "Came back"}])
        walk(store, rec["id"], [["ACTION_PLAN", "rootCause=b"], ["IMPLEMENTATION"], ["EFFECTIVENESS_CHECK", "implementedOn=2026-01-12"]])
        ops.effect(store, rec["id"], "effective", "Fixed", "2026-01-13")
        self.assertEqual((rec["state"], rec["closed"]), ("CLOSED", "2026-01-13"))
