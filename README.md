# quality-event-tracker-py

[![ci](https://github.com/andrew-myers-collab/quality-event-tracker-py/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/quality-event-tracker-py/actions/workflows/ci.yml)

Python port of `quality-event-tracker`. Small teams often track nonconformances (NC), CAPAs, complaints, and supplier corrective action requests (SCAR) in spreadsheets with no workflow rules. Records skip steps, and due dates pass without notice. This tool keeps these records in one local JSON file. It enforces a state workflow per record type, runs due-date clocks, and reports overdue items and effectiveness checks. This port gives the same rules, rule IDs, messages, and results as the original (JavaScript), so a reader can compare the two. It is a light tracker and a teaching model. It uses the Python standard library only.

## Quick start

Requires Python 3.12 or later.

```sh
python -m quality_event_tracker demo                 # full demo on a temp copy
python -m quality_event_tracker demo --extended      # also shows SCAR, lock, attachments and audit
python -m quality_event_tracker sample-data --out qet-store.json
python -m quality_event_tracker overdue --today 2026-03-01   # exit code 1 when items are OVERDUE
python -m unittest discover -s tests -t .            # run the tests
```

Other commands:

```sh
python -m quality_event_tracker init
python -m quality_event_tracker new CAPA --title "Label smear on DEMO-1001" --owner "QE Lead" --priority high
python -m quality_event_tracker set CAPA-0001 rootCause="Worn printer guide"
python -m quality_event_tracker move CAPA-0001 INVESTIGATION --note "Started"
python -m quality_event_tracker link CAPA-0001 NC-0001
python -m quality_event_tracker show CAPA-0001
python -m quality_event_tracker list --type CAPA --open
python -m quality_event_tracker effect CAPA-0001 --result not-effective --note "Smear came back"
python -m quality_event_tracker check
python -m quality_event_tracker scar-report --supplier "Demo Supplier A"
python -m quality_event_tracker attach NC-0001 docs/photo-log.txt --note "Photos of the burr"
python -m quality_event_tracker detach NC-0001 photo-log.txt
python -m quality_event_tracker unlock
python -m quality_event_tracker set NC-0001 lot=DEMO-L-0031 --audit
python -m quality_event_tracker verify-audit
python -m quality_event_tracker sample-data --with-scar --out qet-store-scar.json
```

Global options: `--store FILE` (default `./qet-store.json`), `--today YYYY-MM-DD` (default: env `QET_TODAY`, else the system date), `--format text|json`, `--audit`.

Exit codes: 0 = success; 1 = rule violation, `check` found an ERROR, `overdue` found an OVERDUE item, `scar-report` found an overdue supplier response, or `verify-audit` found a problem; 2 = usage, file, or parse error. Errors print one line to stderr, for example `QE001 NC-0001: OPEN -> CLOSED is not allowed`. The `demo` command exits 0 when all steps work.

## Sample output

Real output of `python -m quality_event_tracker demo`. The demo copies `samples/qet-store.json` to a temp file, uses today = 2026-03-01, runs `overdue`, records a failed effectiveness check on CAPA-0003, and runs `check`.

```
OVERDUE (3)
  CAPA-0002  high  INVESTIGATION   due 2026-02-14   15 days late   QE Lead
  CMP-0002   low   EVALUATION      decision due 2026-02-14   15 days late   Complaint Coordinator
  CAPA-0003  medium  EFFECTIVENESS_CHECK effect due 2026-02-18   11 days late   Process Engineer
DUE SOON within 14 days (2)
  NC-0003    medium  REVIEW          due 2026-03-06   5 days left   Packaging QE
  CAPA-0001  medium  IMPLEMENTATION  due 2026-03-15   14 days left   Packaging QE
Effectiveness: CAPA-0003 not effective -> INVESTIGATION
Check: 2 ERROR, 4 WARN
```

## Workflows

Any open state can go to `CANCELLED` with a `--note`. `CLOSED` and `CANCELLED` are final. A refused move does not change the record. The labels show the `data` fields that a move needs (error `QE002` if a field is missing).

- NC: `OPEN -> REVIEW -> DISPOSITION -> CLOSED`. `REVIEW -> DISPOSITION` needs `disposition` = `use-as-is | rework | scrap | return`. `REVIEW -> CLOSED` needs `disposition = no-action`.
- CAPA: `OPEN -> INVESTIGATION -> ACTION_PLAN -> IMPLEMENTATION -> EFFECTIVENESS_CHECK -> CLOSED`. The moves need `rootCause`, `actions`, `implementedOn` (date), and `effectiveness = effective`. `EFFECTIVENESS_CHECK -> INVESTIGATION` reopens the CAPA.
- COMPLAINT: `OPEN -> EVALUATION` (needs `receivedOn`), then `INVESTIGATION` or `CLOSED` (needs `decision` and `reportabilityDecision`; `CLOSED` also needs `noInvestigationReason`). `INVESTIGATION -> CLOSED`.
- SCAR: `OPEN -> ISSUED -> RESPONSE_REVIEW -> VERIFICATION -> CLOSED`. A rejected response, or a not-effective verification, moves the SCAR back to `ISSUED` with a `--note`. Each reissue adds an entry to `data.responseHistory`, adds 1 to `data.responseRounds`, clears the response fields, and sets `data.issuedOn` to today.

`reportabilityDecision` (`yes|no`) is a decision that a person makes. The tool records the decision and runs its clock. The tool does not decide reportability.

`effect <CAPA_ID> --result effective|not-effective --note TEXT` works only in `EFFECTIVENESS_CHECK`. The result `effective` closes the CAPA. The result `not-effective` adds an entry to `data.effectivenessHistory`, clears `data.rootCause`, and moves the CAPA back to `INVESTIGATION`. The `opened` and `due` dates do not change.

## Clocks

All date math uses calendar days in UTC, from `YYYY-MM-DD` strings only.

| Clock | Formula |
|---|---|
| Due date | `due = opened + targetDays[type][priority]` (a change of priority recalculates `due`) |
| Days open | `daysOpen = (closed or today) - opened` |
| Days left | `daysLeft = due - today`. OVERDUE when the state is open and `daysLeft < 0`. DUE SOON when `0 <= daysLeft <= window` |
| Complaint decision | `decisionDue = receivedOn + decisionDays`. OVERDUE while `reportabilityDecision` is empty and `today > decisionDue` |
| CAPA effectiveness | `effectDue = implementedOn + effectivenessDays`. In `EFFECTIVENESS_CHECK` this clock replaces the due date |
| SCAR response | `responseDue = issuedOn + scarResponseDays`. In `ISSUED` this clock replaces the due date |
| SCAR verification | `verifyDue = acceptedOn + scarVerifyDays`. In `VERIFICATION` this clock replaces the due date |

Target days are example values. Put a `config.json` beside the store to change them (same keys as the original: `targetDays`, `effectivenessDays`, `decisionDays`, `scarResponseDays`, `scarVerifyDays`, `scarRepeatCount`, `scarRepeatDays`, `audit`).

## Checks

`check` runs these rules over the whole store. It exits 1 if it finds an ERROR.

| Code | Level | Finding |
|---|---|---|
| QE010 | ERROR | A link points to a missing ID |
| QE011 | ERROR | A link is one-way |
| QE012 | WARN | Complaint decision clock is overdue |
| QE013 | WARN | Record is OVERDUE (due date, or effectiveness clock) |
| QE014 | ERROR | A CLOSED CAPA has no `data.effectiveness = "effective"` |
| QE015 | ERROR | `closed` or a history date is before `opened` |
| QE016 | WARN | A CLOSED complaint with `decision = investigate` has no linked CAPA or NC |
| QE017 | ERROR | The state is not valid for the record type |
| QE030 | WARN | A SCAR has no linked NC or CAPA |
| QE031 | ERROR | A CLOSED SCAR has no `data.verificationResult = "effective"` |
| QE032 | WARN | SCAR supplier response clock is overdue (replaces QE013) |
| QE033 | WARN | SCAR verification clock is overdue (replaces QE013) |
| QE034 | WARN | A supplier has `scarRepeatCount` or more SCARs opened in the last `scarRepeatDays` days |
| QE040 | WARN | An attached file is missing |
| QE041 | ERROR | An attached file has changed (SHA-256 differs) |

`verify-audit` reports `QE050` (ERROR, the audit chain breaks at `seq N`) and `QE051` (WARN, the store changed outside the tool). Other codes: `QE001` transition not allowed, `QE002` required field missing, `QE003` no such record, `QE020` usage error, `QE021` file error, `QE022` parse error, `QE023` store is locked, `QE099` internal error.

## Design notes

- Standard library only. One module per topic: `dates`, `workflow`, `clocks`, `ops`, `scar`, `check`, `attach`, `audit`, `store`, `cli`.
- Records are plain `dict` objects, so the store file and the JSON reports have the same keys, in the same order, as the original. The store file and the audit file use the same layout, so the audit hashes equal those of the original on the same data.
- Logic functions get `today` as a parameter. Only the CLI reads the system clock, so the tests are stable.
- Atomic writes: write to a temp file, then rename. The advisory write lock `FILE.lock` is created with exclusive mode and removed also after an error.
- `sample.py` builds the sample stores through the real operations. A test checks that the output equals the sample files that were copied from the original.
- Golden tests (`golden/`) run the original tool and compare exit code, stdout, stderr, and the final files. See `golden/README.md`.
- Record types and steps follow the names in ISO 13485:2016 clauses 8.2.2 (complaint handling), 8.3 (control of nonconforming product), and 8.5.2/8.5.3 (corrective and preventive action); SCAR steps follow clauses 7.4.1, 7.4.3, and 8.5.2. The complaint fields follow the record content in FDA 21 CFR 820.35(a) (QMSR, effective 2 Feb 2026). The terms nonconformity, correction, and corrective action come from ISO 9000:2015 clause 3.

## Differences from the original

- Left out: the `serve` command and its read-only web page (HTML and `/api` routes). The command gives a usage error (exit 2).
- Added: the `demo` command (as `demo.js` in the original), with `--extended` for the second demo.
- Added: a test of the sample generator against the sample files, and tests for each rule ID.
- The text of `QE022` parse errors includes the message of the Python JSON parser, not the message of the JavaScript parser. The code, the exit code, and all other messages are the same.
- Messages that show an OS error use the error name (for example `ENOENT`, `EISDIR`). The name can differ by operating system, as in the original.
- The help text names the Python command.
- A year before 0100 is not a valid date, as in the original.
- Every other rule, rounding, exit code, and output field is the same as the original.

## Limits

- This is a light tracker for a small team, not a validated system. It makes no claim of compliance.
- Single user. The write lock (`QE023`) is advisory: it stops a second run of this tool, but not other programs or a text editor. A crash can leave a stale lock; remove it with `unlock`.
- No user accounts, login, or electronic signatures. The `owner` field is a role label only.
- The history is a simple change log. The optional audit sidecar makes edits easy to see, but it is not tamper-proof and it does not identify a person.
- Attachments are references only. The tool does not copy, back up, or open the files. A moved store folder breaks relative paths.
- No email and no web page.
- The SCAR module records requests and clocks. It does not rate suppliers or decide supplier approval.
- The tool does not decide reportability and does not submit regulatory reports.

## Data

All data is synthetic. "Acme Demo Devices", "Demo Supplier A" and "Demo Supplier B", the `DEMO-` product codes, the clinics, and the roles are invented.

This tool is not a validated QMS system and does not make a process compliant.

All data is synthetic.

## License

MIT. See [LICENSE](LICENSE).
