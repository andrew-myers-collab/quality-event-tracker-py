"""Record types, states, transitions and the required fields of a move."""
from .dates import is_date

TYPES = ["NC", "CAPA", "COMPLAINT", "SCAR"]
PREFIX = {"NC": "NC", "CAPA": "CAPA", "COMPLAINT": "CMP", "SCAR": "SCAR"}
PRIORITIES = ["high", "medium", "low"]
FINAL = ["CLOSED", "CANCELLED"]

STATES = {
    "NC": ["OPEN", "REVIEW", "DISPOSITION", "CLOSED", "CANCELLED"],
    "CAPA": ["OPEN", "INVESTIGATION", "ACTION_PLAN", "IMPLEMENTATION", "EFFECTIVENESS_CHECK", "CLOSED", "CANCELLED"],
    "COMPLAINT": ["OPEN", "EVALUATION", "INVESTIGATION", "CLOSED", "CANCELLED"],
    "SCAR": ["OPEN", "ISSUED", "RESPONSE_REVIEW", "VERIFICATION", "CLOSED", "CANCELLED"],
}

# Forward moves per type. Any open state can also go to CANCELLED.
TRANSITIONS = {
    "NC": {"OPEN": ["REVIEW"], "REVIEW": ["DISPOSITION", "CLOSED"], "DISPOSITION": ["CLOSED"]},
    "CAPA": {
        "OPEN": ["INVESTIGATION"],
        "INVESTIGATION": ["ACTION_PLAN"],
        "ACTION_PLAN": ["IMPLEMENTATION"],
        "IMPLEMENTATION": ["EFFECTIVENESS_CHECK"],
        "EFFECTIVENESS_CHECK": ["CLOSED", "INVESTIGATION"],
    },
    "COMPLAINT": {"OPEN": ["EVALUATION"], "EVALUATION": ["INVESTIGATION", "CLOSED"], "INVESTIGATION": ["CLOSED"]},
    "SCAR": {
        "OPEN": ["ISSUED"],
        "ISSUED": ["RESPONSE_REVIEW"],
        "RESPONSE_REVIEW": ["VERIFICATION", "ISSUED"],
        "VERIFICATION": ["CLOSED", "ISSUED"],
    },
}

DISPOSITIONS = ["use-as-is", "rework", "scrap", "return"]
DECISIONS = ["investigate", "no-investigation"]
YES_NO = ["yes", "no"]


def is_open(state):
    return state not in FINAL


def is_empty(v):
    return v is None or v == ""


def is_allowed(rec_type, frm, to):
    if to not in STATES.get(rec_type, []) or frm in FINAL:
        return False
    if to == "CANCELLED":
        return True
    return to in TRANSITIONS.get(rec_type, {}).get(frm, [])


def missing_for(rec, to, note):
    """Return the list of required-field problems for a move of rec to state "to"."""
    d = rec.get("data") or {}
    frm = rec["state"]
    out = []
    if to == "CANCELLED":
        if is_empty(note):
            out.append("CANCELLED needs --note")
        return out
    if rec["type"] == "SCAR":
        from . import scar  # loaded here because scar imports this module
        return scar.missing_for(rec, to, note)
    if rec["type"] == "NC":
        if to == "DISPOSITION" and d.get("disposition") not in DISPOSITIONS:
            out.append("data.disposition must be one of " + "|".join(DISPOSITIONS))
        if to == "CLOSED":
            if is_empty(d.get("disposition")):
                out.append("data.disposition is required")
            elif frm == "REVIEW" and d.get("disposition") != "no-action":
                out.append("REVIEW -> CLOSED needs data.disposition = no-action")
    if rec["type"] == "CAPA":
        if to == "ACTION_PLAN" and is_empty(d.get("rootCause")):
            out.append("data.rootCause is required")
        if to == "IMPLEMENTATION" and is_empty(d.get("actions")):
            out.append("data.actions is required")
        if to == "EFFECTIVENESS_CHECK" and not is_date(d.get("implementedOn")):
            out.append("data.implementedOn must be a date YYYY-MM-DD")
        if to == "CLOSED" and d.get("effectiveness") != "effective":
            out.append('data.effectiveness must be "effective"')
    if rec["type"] == "COMPLAINT":
        if to == "EVALUATION" and not is_date(d.get("receivedOn")):
            out.append("data.receivedOn must be a date YYYY-MM-DD")
        if frm == "EVALUATION":
            if d.get("decision") not in DECISIONS:
                out.append("data.decision must be one of " + "|".join(DECISIONS))
            if d.get("reportabilityDecision") not in YES_NO:
                out.append("data.reportabilityDecision must be yes|no (a user decision)")
            if to == "CLOSED" and is_empty(d.get("noInvestigationReason")):
                out.append("EVALUATION -> CLOSED needs data.noInvestigationReason")
    return out
