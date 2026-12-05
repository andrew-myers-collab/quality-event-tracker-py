"""Command line: parse options, run one command, print, return the exit code."""
import json
import os
import re
import sys
from datetime import date

from . import attach as attach_ops
from . import audit, ops
from .check import check_store
from .clocks import clocks, overdue_report
from .errors import QetError, usage
from .dates import is_date
from .sample import build_scar_sample_store, build_sample_store
from .scar import format_scar_report, scar_report
from .store import dumps, init_store, load_config, load_store, os_code, save_store
from .workflow import is_open

HELP = """Usage: python -m quality_event_tracker <command> [options]
Global options: --store FILE (default ./qet-store.json)  --today YYYY-MM-DD  --format text|json  --audit
Commands:
  init
  new <NC|CAPA|COMPLAINT|SCAR> --title T --owner ROLE [--priority high|medium|low] [--opened YYYY-MM-DD] [--link ID]
  set <ID> <field>=<value> [...]
  move <ID> <STATE> [--note TEXT]
  link <ID> <OTHER_ID>
  show <ID>
  list [--type T] [--state S] [--open]
  overdue [--window DAYS]
  effect <CAPA_ID> --result effective|not-effective --note TEXT
  check
  sample-data [--with-scar] --out FILE
  scar-report [--supplier NAME]
  attach <ID> <FILE> [--note TEXT]
  detach <ID> <NAME>
  unlock
  verify-audit
  demo [--extended]
Exit codes: 0 success, 1 rule violation or OVERDUE items, 2 usage/file/parse error.
"""

VALUE_OPTS = {"store", "today", "format", "title", "owner", "priority", "opened", "link",
              "note", "type", "state", "window", "result", "out", "supplier"}
FLAG_OPTS = {"open", "help", "with-scar", "audit", "extended"}

CLOCK_LABEL = {"due": "due", "effect": "effect due", "decision": "decision due",
               "response": "response due", "verify": "verify due"}


def parse_args(argv):
    pos, opt = [], {}
    i = 0
    while i < len(argv):
        a = argv[i]
        i += 1
        if not a.startswith("--"):
            pos.append(a)
            continue
        key = a[2:]
        if key in FLAG_OPTS:
            opt[key] = True
        elif key in VALUE_OPTS:
            if i >= len(argv):
                raise usage(f"--{key} needs a value")
            opt[key] = argv[i]
            i += 1
        else:
            raise usage(f"unknown option --{key}")
    return pos, opt


def whole_number(v, name):
    if not re.fullmatch(r"[0-9]+", str(v)):
        raise usage(f"--{name} must be a whole number >= 0")
    return int(v)


def plural(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def js_str(v):
    """Text of a value as JavaScript String() shows it."""
    if v is True:
        return "true"
    if v is False:
        return "false"
    if v is None:
        return "null"
    if isinstance(v, float) and v != v:
        return "NaN"
    return str(v)


def compact(v):
    return json.dumps(v, separators=(",", ":"), ensure_ascii=False)


def clock_line(e):
    n = abs(e["daysLeft"])
    tail = f"{plural(n, 'day')} late" if e["daysLeft"] < 0 else f"{plural(n, 'day')} left"
    return (f"  {e['id'].ljust(9)}  {(e['priority'] + '  ').ljust(6)}{e['state'].ljust(15)} "
            f"{CLOCK_LABEL[e['clock']]} {e['date']}   {tail}   {e['owner']}")


def format_overdue(rep, window):
    lines = [f"OVERDUE ({len(rep['overdue'])})", *map(clock_line, rep["overdue"])]
    if not rep["overdue"]:
        lines.append("  (none)")
    lines += [f"DUE SOON within {window} days ({len(rep['dueSoon'])})", *map(clock_line, rep["dueSoon"])]
    if not rep["dueSoon"]:
        lines.append("  (none)")
    return "\n".join(lines)


def format_show(rec, c):
    lines = [
        f"{rec['id']}  {rec['type']}  {rec['state']}",
        f"Title:    {rec['title']}",
        f"Owner:    {rec['owner']}",
        f"Priority: {rec['priority']}",
        f"Opened:   {rec['opened']}   Due: {rec['due']}   Closed: {rec['closed'] or '-'}",
        f"Links:    {', '.join(rec['links']) if rec['links'] else '-'}",
        "Data:",
        *[f"  {k}: {v if isinstance(v, str) else compact(v)}" for k, v in rec["data"].items()],
        "Clocks:",
        *[f"  {k}: {js_str(v)}" for k, v in c.items()],
        "History:",
        *[f"  {h['at']}  {h['from'] or '-'} -> {h['to']}  {h['note']}" for h in rec["history"]],
    ]
    return "\n".join(lines)


def format_list(records):
    if not records:
        return "(no records)"
    return "\n".join(f"{r['id'].ljust(9)}  {r['type'].ljust(9)}  {r['state'].ljust(19)}  {r['priority'].ljust(6)}  due {r['due']}  {r['owner']}: {r['title']}"
                     for r in records)


def system_today():
    return date.today().isoformat()


def take_lock(store_file):
    """Advisory write lock. The tool never breaks a lock by itself."""
    lock = store_file + ".lock"
    try:
        fh = open(lock, "x", encoding="utf-8", newline="\n")
    except FileExistsError:
        raise QetError("QE023", "-", f'store is locked ({lock}); if no writer runs, delete it with "qet unlock"')
    except OSError as e:
        raise QetError("QE021", "-", f"cannot create lock {lock}: {os_code(e)}")
    with fh:
        fh.write(compact({"pid": os.getpid()}) + "\n")


def remove_file(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass


def main(argv, stdout=None, stderr=None, env=None):
    stdout = stdout or sys.stdout
    stderr = stderr or sys.stderr
    env = os.environ if env is None else env

    def out(s):
        stdout.write(s + "\n")

    try:
        pos, opt = parse_args(list(argv))
        cmd, args = (pos[0], pos[1:]) if pos else (None, [])
        if not cmd or opt.get("help") or cmd == "help":
            (stdout if cmd or opt.get("help") else stderr).write(HELP)
            return 0 if cmd or opt.get("help") else 2
        store_file = opt.get("store") or "./qet-store.json"
        fmt = opt.get("format") or "text"
        if fmt not in ("text", "json"):
            raise usage("--format must be text|json")
        today = opt.get("today") or env.get("QET_TODAY") or system_today()
        if not is_date(today):
            raise usage(f'today "{today}" is not a date YYYY-MM-DD')
        store_dir = os.path.dirname(os.path.abspath(store_file))

        def need(n, what):
            if len(args) < n:
                raise usage(f"{cmd} needs {what}")

        def emit(obj, text):
            out(dumps(obj) if fmt == "json" else text)

        def change(fn):
            """Commands that change the store: lock, load, change, save, audit, unlock."""
            if not os.path.exists(store_file):
                load_store(store_file)  # reports "not found"
            take_lock(store_file)
            try:
                store = load_store(store_file)
                config = load_config(store_file)
                audit_on = opt.get("audit") or config["audit"]
                tail = audit.read_tail(store_file) if audit_on else None
                result = fn(store, config)
                save_store(store_file, store)
                if audit_on:
                    recs = result if isinstance(result, list) else [result]
                    ids = [r["id"] for r in recs] + ([opt["link"]] if cmd == "new" and opt.get("link") else [])
                    audit.append(store_file, tail, today, cmd, list(dict.fromkeys(ids)))
                return result
            finally:
                remove_file(store_file + ".lock")

        if cmd == "init":
            init_store(store_file)
            emit({"created": store_file}, f"Created {store_file}")
        elif cmd == "new":
            need(1, "a type")
            rec = change(lambda s, cfg: ops.new_record(s, {
                "type": args[0], "title": opt.get("title"), "owner": opt.get("owner"),
                "priority": opt.get("priority"), "opened": opt.get("opened"), "link": opt.get("link")}, today, cfg))
            emit(rec, rec["id"])
        elif cmd == "set":
            need(2, "<ID> and field=value")
            rec = change(lambda s, cfg: ops.set_fields(s, args[0], args[1:], today, cfg))
            emit(rec, f"{rec['id']}: {rec['history'][-1]['note']}")
        elif cmd == "move":
            need(2, "<ID> and <STATE>")
            seen = []

            def do_move(s, cfg):
                seen.append(ops.find_record(s, args[0])["state"])
                return ops.move(s, args[0], args[1], opt.get("note"), today)

            rec = change(do_move)
            emit(rec, f"{rec['id']}: {seen[0]} -> {rec['state']}")
        elif cmd == "link":
            need(2, "<ID> and <OTHER_ID>")
            a, b = change(lambda s, cfg: ops.link(s, args[0], args[1], today))
            emit([a, b], f"Linked {a['id']} <-> {b['id']}")
        elif cmd == "show":
            need(1, "<ID>")
            rec = ops.find_record(load_store(store_file), args[0])
            c = clocks(rec, today, load_config(store_file))
            emit({**rec, "clocks": c}, format_show(rec, c))
        elif cmd == "list":
            recs = [r for r in load_store(store_file)["records"]
                    if (not opt.get("type") or r["type"] == opt["type"])
                    and (not opt.get("state") or r["state"] == opt["state"])
                    and (not opt.get("open") or is_open(r["state"]))]
            emit(recs, format_list(recs))
        elif cmd == "overdue":
            window = 14 if opt.get("window") is None else whole_number(opt["window"], "window")
            rep = overdue_report(load_store(store_file)["records"], today, window, load_config(store_file))
            emit({"today": today, "window": window, **rep}, format_overdue(rep, window))
            return 1 if rep["overdue"] else 0
        elif cmd == "effect":
            need(1, "<CAPA_ID>")
            rec = change(lambda s, cfg: ops.effect(s, args[0], opt.get("result"), opt.get("note"), today))
            word = "effective" if opt.get("result") == "effective" else "not effective"
            emit(rec, f"Effectiveness: {rec['id']} {word} -> {rec['state']}")
        elif cmd == "check":
            findings = check_store(load_store(store_file), today, load_config(store_file), store_dir)
            errors = sum(1 for f in findings if f["level"] == "ERROR")
            warns = len(findings) - errors
            lines = [f"{f['code']} {f['level'].ljust(5)} {f['id']}: {f['message']}" for f in findings]
            emit({"findings": findings, "errors": errors, "warnings": warns},
                 "\n".join([*lines, f"Check: {errors} ERROR, {warns} WARN"]))
            return 1 if errors else 0
        elif cmd == "sample-data":
            file = opt.get("out") or store_file
            if os.path.exists(file):
                raise QetError("QE021", "-", f"{file} already exists")
            save_store(file, build_scar_sample_store() if opt.get("with-scar") else build_sample_store())
            emit({"created": file}, f"Wrote synthetic store {file} (use --today 2026-03-01)")
        elif cmd == "scar-report":
            rep = scar_report(load_store(store_file)["records"], today, load_config(store_file), opt.get("supplier"))
            emit(rep, format_scar_report(rep))
            return 1 if any(s["responseOverdue"] > 0 for s in rep["suppliers"]) else 0
        elif cmd == "attach":
            need(2, "<ID> and <FILE>")

            def do_attach(s, cfg):
                ops.find_record(s, args[0])  # QE003 before the file is read
                return attach_ops.attach(s, args[0], attach_ops.file_info(args[1], store_dir), opt.get("note"), today)

            rec = change(do_attach)
            emit(rec, f"{rec['id']}: {rec['history'][-1]['note']}")
        elif cmd == "detach":
            need(2, "<ID> and <NAME>")
            rec = change(lambda s, cfg: attach_ops.detach(s, args[0], args[1], today))
            emit(rec, f"{rec['id']}: {rec['history'][-1]['note']}")
        elif cmd == "unlock":
            lock = store_file + ".lock"
            existed = os.path.exists(lock)
            remove_file(lock)
            emit({"removed": lock if existed else None}, f"Removed {lock}" if existed else f"No lock {lock}")
        elif cmd == "verify-audit":
            entries, findings = audit.verify(store_file)
            lines = [f"{f['code']} {f['level'].ljust(5)} {f['id']}: {f['message']}" for f in findings]
            word = "entry" if entries == 1 else "entries"
            emit({"entries": entries, "findings": findings},
                 "\n".join([*lines, f"Audit: {entries} {word}: {'problem found' if findings else 'ok'}"]))
            return 1 if findings else 0
        elif cmd == "demo":
            from .demo import run_demo
            return run_demo(out, bool(opt.get("extended")))
        elif cmd == "serve":
            raise usage('"serve" is not part of the Python port (the web page is left out)')
        else:
            raise usage(f'unknown command "{cmd}" (run "qet help")')
        return 0
    except QetError as e:
        stderr.write(f"{e.code} {e.id}: {e.message}\n")
        return e.exit
    except Exception as e:  # any other failure is an internal error
        stderr.write(f"QE099 -: {e}\n")
        return 2
