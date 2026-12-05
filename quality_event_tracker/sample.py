"""Synthetic store for "Acme Demo Devices", built for today = 2026-03-01.
The records go through the real operations, so the history is what the tool writes.
Two link defects are planted by hand at the end, as a manual file edit would do."""
from .clocks import merge_config
from .ops import find_record, link, move, new_record, set_fields
from .store import empty_store

SAMPLE_TODAY = "2026-03-01"


class _Builder:
    def __init__(self, store):
        self.s = store
        self.cfg = merge_config({})

    def mk(self, rec_type, title, owner, priority, opened, link_id=None):
        opts = {"type": rec_type, "title": title, "owner": owner, "priority": priority, "opened": opened, "link": link_id}
        return new_record(self.s, opts, opened, self.cfg)["id"]

    def set(self, rec_id, at, *pairs):
        set_fields(self.s, rec_id, list(pairs), at, self.cfg)

    def mv(self, rec_id, to, at, note=None):
        move(self.s, rec_id, to, note, at)


def build_sample_store():
    s = empty_store()
    b = _Builder(s)
    mk, st, mv = b.mk, b.set, b.mv

    # Nonconformances (6)
    nc1 = mk("NC", "Burr on edge of DEMO-1001 housing", "Production QE", "medium", "2025-12-10")
    mv(nc1, "REVIEW", "2025-12-12")
    st(nc1, "2025-12-19", "disposition=rework", "lot=DEMO-L-0031")
    mv(nc1, "DISPOSITION", "2025-12-20")
    mv(nc1, "CLOSED", "2026-01-05", "Rework done, 12 of 12 parts pass")

    nc2 = mk("NC", "Wrong torque on DEMO-1004 cap", "Production QE", "low", "2026-01-20")
    mv(nc2, "REVIEW", "2026-01-22")
    st(nc2, "2026-01-25", "disposition=scrap")
    mv(nc2, "DISPOSITION", "2026-01-25")

    nc3 = mk("NC", "Label print offset on DEMO-1001 pouch", "Packaging QE", "medium", "2026-01-20")
    mv(nc3, "REVIEW", "2026-01-21")

    mk("NC", "Scratch on DEMO-1007 tray lid", "Production QE", "low", "2026-02-20")

    nc5 = mk("NC", "Scratch on DEMO-1007 tray lid (second entry)", "Production QE", "low", "2026-02-21")
    mv(nc5, "CANCELLED", "2026-02-22", "Duplicate of NC-0004")

    nc6 = mk("NC", "Carton count short by 1 on DEMO-1010", "Warehouse QE", "high", "2026-02-02")
    mv(nc6, "REVIEW", "2026-02-03")
    st(nc6, "2026-02-05", "disposition=no-action", "reason=Count error at receipt, stock correct")
    mv(nc6, "CLOSED", "2026-02-05", "No product impact")

    # CAPAs (4)
    capa1 = mk("CAPA", "Pouch label offset repeats across lots", "Packaging QE", "medium", "2025-12-15")
    mv(capa1, "INVESTIGATION", "2025-12-16")
    st(capa1, "2026-01-10", "rootCause=Printer guide worn past limit")
    mv(capa1, "ACTION_PLAN", "2026-01-10")
    st(capa1, "2026-01-20", "actions=Replace guide; add weekly guide check")
    mv(capa1, "IMPLEMENTATION", "2026-01-21")

    capa2 = mk("CAPA", "Label smear on DEMO-1001", "QE Lead", "high", "2025-12-16")
    st(capa2, "2025-12-16", "problem=Smear on 4 of 50 labels")
    mv(capa2, "INVESTIGATION", "2025-12-18")

    capa3 = mk("CAPA", "Seal width drift on DEMO-1004", "Process Engineer", "medium", "2025-09-01")
    mv(capa3, "INVESTIGATION", "2025-09-03")
    st(capa3, "2025-09-20", "rootCause=Heater bar temperature not controlled")
    mv(capa3, "ACTION_PLAN", "2025-09-20")
    st(capa3, "2025-10-08", "actions=Add closed-loop heater control")
    mv(capa3, "IMPLEMENTATION", "2025-10-10")
    st(capa3, "2025-11-21", "implementedOn=2025-11-20")
    mv(capa3, "EFFECTIVENESS_CHECK", "2025-11-21")

    capa4 = mk("CAPA", "Missing IFU in DEMO-1010 kits", "QE Lead", "high", "2025-06-02")
    mv(capa4, "INVESTIGATION", "2025-06-03")
    st(capa4, "2025-06-20", "rootCause=Kit checklist did not list the IFU")
    mv(capa4, "ACTION_PLAN", "2025-06-20")
    st(capa4, "2025-07-01", "actions=Update kit checklist; add weight check")
    mv(capa4, "IMPLEMENTATION", "2025-07-02")
    st(capa4, "2025-09-16", "implementedOn=2025-09-15")
    mv(capa4, "EFFECTIVENESS_CHECK", "2025-09-16")
    st(capa4, "2025-12-15", "effectiveness=effective")
    mv(capa4, "CLOSED", "2025-12-15", "No missing IFU in 40 lots")

    # Complaints (5)
    cmp1 = mk("COMPLAINT", "Customer reports loose cap on DEMO-1004", "Complaint Coordinator", "medium", "2025-12-01")
    st(cmp1, "2025-12-01", "receivedOn=2025-12-01", "customer=Example Clinic A")
    mv(cmp1, "EVALUATION", "2025-12-02")
    st(cmp1, "2025-12-04", "decision=investigate", "reportabilityDecision=no")
    mv(cmp1, "INVESTIGATION", "2025-12-05")
    mv(cmp1, "CLOSED", "2026-01-10", "Investigation complete")

    cmp2 = mk("COMPLAINT", "Pouch hard to open on DEMO-1001", "Complaint Coordinator", "low", "2026-01-15")
    st(cmp2, "2026-01-15", "receivedOn=2026-01-15", "customer=Example Clinic B")
    mv(cmp2, "EVALUATION", "2026-01-16")

    cmp3 = mk("COMPLAINT", "Smeared lot number on DEMO-1001 label", "Complaint Coordinator", "medium", "2026-02-05")
    st(cmp3, "2026-02-05", "receivedOn=2026-02-04", "customer=Example Clinic C")
    mv(cmp3, "EVALUATION", "2026-02-05")
    st(cmp3, "2026-02-09", "decision=investigate", "reportabilityDecision=no")
    mv(cmp3, "INVESTIGATION", "2026-02-09")

    mk("COMPLAINT", "Tray lid cracked on arrival, DEMO-1007", "Complaint Coordinator", "high", "2026-02-25")

    cmp5 = mk("COMPLAINT", "Test entry", "Complaint Coordinator", "low", "2026-02-10")
    mv(cmp5, "CANCELLED", "2026-02-11", "Entered in error")

    # Two-way links
    link(s, capa2, nc1, "2025-12-16")
    link(s, cmp3, capa2, "2026-02-10")

    # Planted defects (manual edits, no history entry)
    find_record(s, capa1)["links"].append(nc3)  # QE011 one-way link
    find_record(s, nc2)["links"].append("CAPA-0099")  # QE010 missing record
    return s


def build_scar_sample_store():
    """The base sample plus four SCARs for two invented suppliers, built for today = 2026-03-01."""
    s = build_sample_store()
    b = _Builder(s)
    st, mv = b.set, b.mv

    def mk(title, priority, opened, link_id=None):
        return b.mk("SCAR", title, "Supplier QE", priority, opened, link_id)

    # Closed after one rejected response.
    s1 = mk("Burrs on DEMO-1001 housing from molder", "medium", "2025-12-11", "NC-0001")
    st(s1, "2025-12-12", "supplier=Demo Supplier A", "partCode=DEMO-1001", "problem=Burr on edge, 12 parts", "issuedOn=2025-12-12")
    mv(s1, "ISSUED", "2025-12-12")
    st(s1, "2025-12-29", "responseReceivedOn=2025-12-29", "supplierRootCause=Operator error", "supplierAction=Retrain operator")
    mv(s1, "RESPONSE_REVIEW", "2025-12-29")
    st(s1, "2026-01-02", "responseDecision=rejected")
    mv(s1, "ISSUED", "2026-01-02", "Root cause not shown by data")
    st(s1, "2026-01-12", "responseReceivedOn=2026-01-12", "supplierRootCause=Worn trim die", "supplierAction=Replace die; add die wear check")
    mv(s1, "RESPONSE_REVIEW", "2026-01-12")
    st(s1, "2026-01-14", "responseDecision=accepted", "acceptedOn=2026-01-14", "verificationPlan=Inspect next 3 lots at receipt")
    mv(s1, "VERIFICATION", "2026-01-14")
    st(s1, "2026-02-16", "verificationResult=effective", "verifiedOn=2026-02-16")
    mv(s1, "CLOSED", "2026-02-16", "3 lots pass, no burrs")

    # Supplier response is late.
    s2 = mk("Cap torque out of range on DEMO-1004", "low", "2026-01-21", "NC-0002")
    st(s2, "2026-01-22", "supplier=Demo Supplier A", "partCode=DEMO-1004", "problem=Torque low on 5 of 20 caps", "issuedOn=2026-01-22")
    mv(s2, "ISSUED", "2026-01-22")

    # Not issued yet and not linked.
    s3 = mk("Tray lid scratches on DEMO-1007", "low", "2026-02-20")
    st(s3, "2026-02-20", "supplier=Demo Supplier A", "partCode=DEMO-1007")

    # In verification.
    s4 = mk("Pouch label stock curls, DEMO-1001", "medium", "2026-01-20", "CAPA-0001")
    st(s4, "2026-01-21", "supplier=Demo Supplier B", "partCode=DEMO-1001", "problem=Label stock curls at edge", "issuedOn=2026-01-21")
    mv(s4, "ISSUED", "2026-01-21")
    st(s4, "2026-02-10", "responseReceivedOn=2026-02-10", "supplierRootCause=Storage humidity not controlled", "supplierAction=Add humidity control")
    mv(s4, "RESPONSE_REVIEW", "2026-02-10")
    st(s4, "2026-02-20", "responseDecision=accepted", "acceptedOn=2026-02-20", "verificationPlan=Check curl on next 2 lots")
    mv(s4, "VERIFICATION", "2026-02-20")
    return s
