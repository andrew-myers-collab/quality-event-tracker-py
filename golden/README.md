# Golden files

These files come from the original `quality-event-tracker` (JavaScript). The original ran on its own synthetic
sample data, with fixed `--today` dates. Each case folder holds:

- `store.json`: the input store (a copy of the original sample, or a small clean store built with the original commands).
- `expected.json`: for each step, the arguments (`{store}` is the store path), the exit code, stdout, and stderr
  (the temp folder is shown as `<DIR>`).
- `final-*`: the files that the steps wrote (store, audit sidecar), compared after the last step.

| Case | Input | What it covers |
|---|---|---|
| `clean` | small store, 1 NC + 1 CAPA | no findings, exit 0, text and JSON |
| `defects` | base sample | planted defects (QE010, QE011, QE012, QE013), overdue and due soon, `list`, `show` |
| `edge` | SCAR sample | SCAR clocks, QE030/QE032/QE033/QE034, supplier filter, a date on the due boundary |
| `mutate` | base sample | write commands and refused moves, with the final store |
| `audit` | base sample | `--audit` chain, with the final store and audit file |

The tests in `tests/test_golden.py` run each step and compare exit code, stdout, stderr, and final files.
