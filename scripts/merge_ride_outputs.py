#!/usr/bin/env python3
"""Turn per-module and per-NOD-group JSON into the sample layout.

  Sanskriti_Tiwari_idflakies.csv
  Sanskriti_Tiwari_nondex.csv
  Sanskriti_Tiwari_flakesync.csv   (one row per selected input NOD test)
  Sanskriti_Tiwari_summary.csv
  Sanskriti_Tiwari_per_project.csv (one row per selected input module)
  Sanskriti_Tiwari_report.md
  table_cells/*.csv

Values come only from the result JSON of this run. A selected input with no
result file, or a test missing from its group's file, gets status no_result
and blank fields. "New" means the test name never appears in IDoFT pr-data.csv.
"""

import csv
import hashlib
import json
import os
import re
import shutil
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_failures import canon, classify_flakesync  # noqa: E402

PR_DATA = os.environ.get("PR_DATA", "pr-data.csv")
DETECT_DIR = os.environ.get("DETECT_DIR", "detect_results")
FS_DIR = os.environ.get("FS_DIR", "fs_results")
OUT = os.environ.get("OUT_DIR", "Sanskriti_Tiwari")
MODULES = os.environ.get("MODULES_CSV", "inputs/modules.csv")
GROUPS = os.environ.get("GROUPS_CSV", "inputs/nod_groups.csv")
DETECT_IDXS = json.loads(os.environ.get("DETECT_IDXS", "[]"))
GROUP_IDXS = json.loads(os.environ.get("GROUP_IDXS", "[]"))
FS_INPUT_DIR = os.environ.get("FS_INPUT_DIR", "fs_input")
# Re-parsing an older run: say where the data came from, and keep its FlakeSync CSV.
SOURCE_NOTE = os.environ.get("SOURCE_NOTE", "")
FS_EARLIER_NOTE = os.environ.get("FS_EARLIER_NOTE", "")

FS_COLUMNS = [
    "project", "url", "sha", "checked_out_sha", "module", "test", "jdk", "build",
    "baseline_runs", "baseline_pass", "baseline_fail", "baseline_not_run", "baseline_class",
    "concurrentfind_rc", "concurrent_methods",
    "delaylocs_rc", "delay_locations", "failing_delay", "delayed_failure",
    "deltadebug_rc", "minimized_locations",
    "critsearch_rc", "critical_points",
    "barrierpointsearch_rc", "barrier_points",
    "patch_rc", "patch_files",
    "patch_verification", "verify_pass", "verify_runs",
    "status", "note", "cleanup", "log_dir", "seconds",
    "failure_validity", "failure_rule",
]


def module_label(m: str) -> str:
    m = (m or "").strip()
    return "(root)" if m in ("", ".") else m


def load_known(path):
    with open(path, encoding="utf-8") as f:
        return {canon(r["Fully-Qualified Test Name (packageName.ClassName.methodName)"])
                for r in csv.DictReader(f)}


def load_inputs(path):
    with open(path, encoding="utf-8") as f:
        return {int(r["idx"]): r for r in csv.DictReader(f)}


def load_result(folder, idx):
    path = os.path.join(folder, f"{idx}.json")
    if not os.path.isfile(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_csv(path, header, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def dedup(rows):
    seen, out = set(), []
    for r in rows:
        if r not in seen:
            seen.add(r)
            out.append(r)
    return out


def write_validity_csv(cand, evidence_files):
    write_csv(os.path.join(OUT, "Sanskriti_Tiwari_failure_validity.csv"),
              ["tool", "project_name", "sha", "module", "test", "source", "validity", "rule", "reason",
               "evidence", "evidence_file"],
              [[r["tool"], inp["project"], inp["sha"], module_label(inp["module"]), r["test"], r["source"],
                r["validity"], r["rule"], r["reason"], " || ".join(r["evidence"]), evidence_files.get(id(r), "")]
               for inp, r in cand])


FLAKY_COLUMNS = ["Tool", "Flaky Result (e.g. pass 74/100)", "In pr-data (yes/no)", "Project URL", "SHA Detected",
                 "Module Path", "Fully-Qualified Test Name (packageName.ClassName.methodName)", "Category",
                 "Status", "PR Link", "Notes"]


def norm_url(u):
    u = (u or "").strip().lower().rstrip("/")
    return u[:-4] if u.endswith(".git") else u


def write_flaky_tests_csv(cand, evidence_files):
    """One row per valid flaky test, in IDoFT pr-data.csv layout plus Tool / Flaky Result / In pr-data.
    Status and PR Link are copied from pr-data.csv only when the test is listed there."""
    idoft = {}
    with open(PR_DATA, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            k = (norm_url(r["Project URL"]),
                 canon(r["Fully-Qualified Test Name (packageName.ClassName.methodName)"]))
            idoft.setdefault(k, []).append(r)
    rows, seen = [], set()
    for inp, r in cand:
        if r["validity"] != "valid":
            continue
        test = canon(r["test"])
        module = "." if module_label(inp["module"]) == "(root)" else inp["module"]
        if (r["tool"], norm_url(inp["url"]), inp["sha"], module, test) in seen:
            continue
        seen.add((r["tool"], norm_url(inp["url"]), inp["sha"], module, test))
        known = idoft.get((norm_url(inp["url"]), test), [])
        ref = next((k for k in known if k["SHA Detected"] == inp["sha"]), known[0] if known else None)
        notes = [f"evidence: {evidence_files.get(id(r), '')}", f"rules: {r['rule']}"]
        if r.get("reason"):
            notes.append(r["reason"])
        if ref is not None:
            notes.append(f"IDoFT lists it as {ref['Category']} at SHA {ref['SHA Detected'][:10]}")
        rows.append([r["tool"], r.get("flaky_result", ""), "yes" if ref else "no", inp["url"], inp["sha"], module,
                     test, r.get("category") or {"NonDex": "ID", "iDFlakies": "OD"}.get(r["tool"], ""), ref["Status"] if ref else "", ref["PR Link"] if ref else "",
                     "; ".join(notes)])
    write_csv(os.path.join(OUT, "Sanskriti_Tiwari_flaky_tests.csv"), FLAKY_COLUMNS, rows)


def safe(s):
    return re.sub(r"[^A-Za-z0-9_.@-]+", "_", s)


def write_valid_logs(cand):
    """valid_failure_logs/<tool>/<project>__<module>__<sha10>__<test>.txt for valid rows only."""
    paths = {}
    for inp, r in cand:
        if r["validity"] != "valid":
            continue
        name = (f"{safe(inp['project'].replace('/', '__'))}__{safe(module_label(inp['module']))}"
                f"__{inp['sha'][:10]}__{safe(r['test'])}.txt")
        if len(name.encode()) > 200:
            digest = hashlib.sha1(name.encode()).hexdigest()[:10]
            name = name[:180] + f"__{digest}.txt"
        rel = os.path.join("valid_failure_logs", r["tool"], name)
        os.makedirs(os.path.join(OUT, "valid_failure_logs", r["tool"]), exist_ok=True)
        with open(os.path.join(OUT, rel), "w", encoding="utf-8") as f:
            f.write(f"tool: {r['tool']}\nproject: {inp['project']}\nsha: {inp['sha']}\n"
                    f"module: {module_label(inp['module'])}\ntest: {r['test']}\n"
                    f"rules matched: {r['rule']}\n")
            if r["reason"]:
                f.write(f"note: {r['reason']}\n")
            f.write("\nevidence (file:line: text):\n")
            f.writelines(f"  {e}\n" for e in r["evidence"])
            f.write("\nlog excerpt:\n")
            f.writelines(f"{line}\n" for line in r["excerpt"])
        paths[id(r)] = rel
    return paths


RULE_TEXT = [
    ("B1", "build_ok()", "The module must have installed. `install.log` is only written by "
     "`lib_build.sh` after `mvn install` succeeded with one of the JDKs."),
    ("I1", "idf_started()", "iDFlakies must have printed `ROUNDS_CALCULATED`. That line comes after "
     "iDFlakies compiled the project and ran the tests in their original order, so a failure before it "
     "is a compile, dependency or plugin problem, not a test result."),
    ("I2", "idf_verified()", "After that line, iDFlakies must print `Verified <test>, status: expected "
     "FAILURE/ERROR, got FAILURE/ERROR`: it re-ran the failing order and the test failed again."),
    ("I3", "idf_revealed()", "When the `.dtfixingtools` folder was saved: `flaky-lists.json` names two "
     "runs, the test in its intended order and in the order iDFlakies found. In one run's result file the "
     "test must be FAILURE or ERROR, and in the other PASS."),
    ("I4", "idf_exception()", "The exception iDFlakies printed for the test in the failing run must not be "
     "an infrastructure error (X1). If the test method is not in the stack trace (async tests), the "
     "exception is found by the top frame in the run's result file."),
    ("N1", "nd_started()", "NonDex must have started a surefire run (`nondexExecid=` line). Without it the "
     "tool failed while compiling or resolving plugins."),
    ("N2", "nd_clean_failure()", "If the test also fails in NonDex's first, clean run (no shuffling), the "
     "failure is not caused by NonDex: validity `fails_in_clean_run`, not counted."),
    ("N3", "nd_shuffled_failure(), sf_failure(), sf_summary()", "In a shuffled run, surefire must report "
     "the test as failed: a per-test `<<< FAILURE!` / `<<< ERROR!` line, an entry in surefire's "
     "`Failed tests:` / `Tests in error:` / `Failures:` / `Errors:` summary, or a `<failure>`/`<error>` "
     "in a `TEST-*.xml` file."),
    ("N4", "nd_exception()", "The exception under that line must not be an infrastructure error (X1)."),
    ("X1", "infra_reason()", "Infrastructure errors are not test failures: missing classes or methods "
     "(NoClassDefFoundError, ClassNotFoundException, NoSuchMethodError, ...), `Unresolved compilation "
     "problem`, a crashed forked JVM (SurefireBooterForkException, `The forked VM terminated`), timeouts "
     "(TestTimedOutException, TimeoutException, `timed out after`) and OutOfMemoryError."),
    ("F1", "classify_flakesync()", "FlakeSync (only tests with a `reproduced*` status): the module's "
     "`install.log` must end in BUILD SUCCESS."),
    ("F2", "classify_flakesync()", "Without any delay the test passed 10 of 10 runs, so the failure needs "
     "FlakeSync's delay."),
    ("F3", "classify_flakesync()", "A delayed run's surefire XML shows the test as failed (`delayed_failure.txt`, "
     "written by `test_outcome()` in `flakesync_tests.py`), and `delaylocs.log` has `Surefire failed when "
     "running tests for <that run> with delay: D`."),
    ("F4", "classify_flakesync()", "That exception is not an infrastructure error (X1), e.g. a TimeoutException "
     "is not counted."),
    ("R1", "idf_pass_count()", "Flaky Result of an iDFlakies test: passes / runs over every saved iDFlakies "
     "run that ran it. Category OD-Vic if it failed in the revealed order, OD-Brit if in the intended order."),
    ("R2", "nd_pass_count()", "Flaky Result of a NonDex test: passes / shuffled executions that ran it "
     "(from the TEST-*.xml reports). Category ID."),
    ("R3", "classify_flakesync()", "Flaky Result of a FlakeSync test: passes without delay, then the delay it "
     "failed with. Category NOD."),
    ("L1", "run_legacy()", "Only when re-checking an older run: if that run kept no log folder for the "
     "row's project+SHA, or wrote two SHAs into one folder, the row cannot be checked and is not counted "
     "(`no_log` / `log_overwritten`)."),
]


def excerpt_block(lines, limit=14):
    out = [ln if len(ln) <= 220 else ln[:220] + " ..." for ln in lines[:limit]]
    if len(lines) > limit:
        out.append(f"... ({len(lines) - limit} more lines)")
    return ["```"] + out + ["```"]


def pick_examples(cand):
    def key(item):
        inp, r = item
        return (inp["project"], inp["sha"], r["test"])

    valid = sorted([c for c in cand if c[1]["validity"] == "valid"], key=key)
    accepted, seen = [], set()
    tests = [
        lambda r: r["tool"] == "iDFlakies",
        lambda r: r["tool"] == "NonDex" and any("<<<" in e for e in r["evidence"]),
        lambda r: r["tool"] == "NonDex" and r["evidence"] and not any("<<<" in e for e in r["evidence"]),
        lambda r: r["tool"] == "NonDex",
        lambda r: True,
    ]
    for t in tests:
        for inp, r in valid:
            if len(accepted) < 3 and t(r) and inp["project"] not in seen:
                accepted.append((inp, r))
                seen.add(inp["project"])
                break
    rejected, seen = [], set()
    order = ["not_a_test_failure", "build_failure", "fails_in_clean_run", "log_overwritten", "no_log"]
    pool = sorted([c for c in cand if c[1]["validity"] != "valid"],
                  key=lambda c: (not c[1]["excerpt"], order.index(c[1]["validity"]), key(c)))
    for want_new_validity in (True, False):
        for inp, r in pool:
            if len(rejected) >= 3:
                break
            kinds = {x[1]["validity"] for x in rejected}
            if (r["validity"] in kinds) == want_new_validity or inp["project"] in seen:
                continue
            rejected.append((inp, r))
            seen.add(inp["project"])
    return accepted, rejected


def write_parsing_report(cand, evidence_files):
    validity = Counter((r["tool"], r["validity"]) for _, r in cand)
    rules = Counter((r["tool"], r["validity"], r["rule"]) for _, r in cand)
    accepted, rejected = pick_examples(cand)
    L = ["# Failure parsing report", ""]
    if SOURCE_NOTE:
        L += [SOURCE_NOTE, ""]
    L += [
        "## Where failures are parsed",
        "",
        "iDFlakies, NonDex and FlakeSync failures are checked in one script, `scripts/parse_failures.py`."
        " Its header comment lists every rule and the function that applies it.",
        "",
        "| File | Function | What it parses |",
        "|---|---|---|",
        "| `scripts/parse_failures.py` | `IdfContext` | `idflakies.log`, `idflakies-out/**/flaky-lists.json`,"
        " `detection-results/list.txt` |",
        "| `scripts/parse_failures.py` | `NdContext`, `sf_failure`, `sf_summary` | `nondex.log` (split per"
        " `nondexExecid=` run), `nondex-out/**/TEST-*.xml`, `failures` files, the `Across all seeds:` lists |",
        "| `scripts/parse_failures.py` | `classify_idf`, `classify_nd` | apply the rules below to each test |",
        "| `scripts/parse_failures.py` | `classify_flakesync` | FlakeSync's `install.log`, `delaylocs.log`,"
        " `delayed_failure.txt` for each reproduced test |",
        "| `scripts/parse_failures.py` | `run_legacy` | re-checks an older run's CSV rows against its logs |",
        "| `scripts/merge_ride_outputs.py` | `write_flaky_tests_csv` | `Sanskriti_Tiwari_flaky_tests.csv`: one row"
        " per valid flaky test in IDoFT layout; Status and PR Link only from pr-data.csv |",
        "| `scripts/merge_ride_outputs.py` | `main` | counts: only rows with validity `valid` are counted;"
        " a test found in two modules or by both tools is counted once |",
        "",
        "Copies of these scripts are in `code/` next to this report.",
        "",
        "Other scripts do not decide what counts as a failure: `run_module.sh` runs the tools and copies"
        " `.dtfixingtools` / `.nondex` into the log folder, `merge_ride_outputs.py` writes these files"
        " from the JSON, and `exclude_overlap.py` only reads the validity. FlakeSync's own runs are"
        " parsed separately in `scripts/flakesync_tests.py` (`test_outcome` reads surefire XML,"
        " `stage_state` reads exit codes and `EXCEPTION_RE` in the goal logs).",
        "",
        "## Rules, in plain words",
        "",
        "A test counts as flaky (`valid`) only if every rule for its tool holds. Rules are checked in"
        " order; the first one that fails decides the validity, and `rule` in the CSV names it."
        " For valid rows `rule` lists every rule that was checked.",
        "",
        "| Rule | Function | Meaning |",
        "|---|---|---|",
    ]
    L += [f"| {rid} | `{fn}` | {txt} |" for rid, fn, txt in RULE_TEXT]
    L += [
        "",
        "Validity values: `valid` (counted); `build_failure` (B1, I1, N1 or F1 failed); `not_a_test_failure`"
        " (I2, I3, I4, N3, N4, F2, F3 or F4 failed); `fails_in_clean_run` (N2); `log_overwritten` / `no_log` (L1)."
        " Rows that are not valid are kept in every CSV and left out of every count.",
        "",
        "## Results of the rules",
        "",
        "| Tool | Validity | Rule | Rows |",
        "|---|---|---|---:|",
    ]
    L += [f"| {t} | {v} | {r} | {n} |" for (t, v, r), n in sorted(rules.items())]
    L += ["", f"Total rows: {sum(validity.values())}. Valid: "
          f"{sum(n for (t, v), n in validity.items() if v == 'valid')}.", ""]
    for title, items in (("Accepted examples", accepted), ("Rejected examples", rejected)):
        L += [f"## {title}", ""]
        if not items:
            L += ["None in this data.", ""]
        for n, (inp, r) in enumerate(items, 1):
            L += [f"### {n}. {r['tool']}: `{r['test']}`", "",
                  f"{inp['project']} @ `{inp['sha'][:10]}`, module {module_label(inp['module'])}."
                  f" Validity **{r['validity']}**, rule `{r['rule']}`."
                  + (f" Reason: {r['reason']}." if r["reason"] else ""), ""]
            if id(r) in evidence_files:
                L += [f"Full evidence: `{evidence_files[id(r)]}`", ""]
            L += excerpt_block(r["excerpt"] or r["evidence"] or ["(no log lines: " + r["reason"] + ")"]) + [""]
    with open(os.path.join(OUT, "FAILURE_PARSING_REPORT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def main():
    known = load_known(PR_DATA)
    modules = load_inputs(MODULES)
    groups = load_inputs(GROUPS)
    os.makedirs(OUT, exist_ok=True)
    if os.path.isdir(os.path.join(OUT, "valid_failure_logs")):
        shutil.rmtree(os.path.join(OUT, "valid_failure_logs"))
    cells = os.path.join(OUT, "table_cells")

    idf_rows, nd_rows, per, settings, cand = [], [], [], set(), []
    for idx in DETECT_IDXS:
        inp = modules[idx]
        doc = load_result(DETECT_DIR, idx)
        if doc is None:
            per.append([inp["project"], inp["sha"], module_label(inp["module"]), "no_result",
                        "", "", "", "", "", "", "", "", "", "", ""])
            continue
        settings.add(json.dumps(doc.get("settings", {}), sort_keys=True))
        idf = [canon(t) for t in doc.get("idflakies") or []]
        nd = [canon(t) for t in doc.get("nondex") or []]
        built = doc.get("build") == "install ok"
        idf_rows += [(inp["project"], inp["sha"], t) for t in idf]
        nd_rows += [(inp["project"], inp["sha"], t) for t in nd]
        rows = doc.get("candidates") or []
        cand += [(inp, r) for r in rows]
        per.append([
            inp["project"], inp["sha"], module_label(inp["module"]), doc.get("build", ""),
            doc.get("jdk", ""), doc.get("idflakies_run", ""), doc.get("nondex_run", ""),
            len(idf) if built else "", len(nd) if built else "",
            len(set(idf) & set(nd)) if built else "", len(set(idf) | set(nd)) if built else "",
            sum(1 for r in rows if r["tool"] == "iDFlakies" and r["validity"] != "valid"),
            sum(1 for r in rows if r["tool"] == "NonDex" and r["validity"] != "valid"),
            doc.get("log_dir", ""), "; ".join(doc.get("parse_errors") or []),
        ])

    idf_rows, nd_rows = dedup(idf_rows), dedup(nd_rows)
    evidence_files = write_valid_logs(cand)
    both_rows = sorted(set(idf_rows) & set(nd_rows))
    union = {}
    for key in idf_rows:
        union[key] = "iDFlakies"
    for key in nd_rows:
        union[key] = "iDFlakies+NonDex" if key in union else "NonDex"
    unique_rows = [(p, s, t, how) for (p, s, t), how in sorted(union.items())]
    both_how = [(p, s, t, "iDFlakies+NonDex") for p, s, t in both_rows]

    def is_new(test):
        return canon(test) not in known

    def split_new(rows):
        return [r for r in rows if is_new(r[2])]

    head3 = ["project_name", "sha", "flaky_tests"]
    head4 = head3 + ["found_by"]
    # Every candidate stays in the tool CSVs; only validity == valid is counted.
    for tool, name in (("iDFlakies", "idflakies"), ("NonDex", "nondex")):
        write_csv(os.path.join(OUT, f"Sanskriti_Tiwari_{name}.csv"),
                  head3 + ["module", "validity", "rule", "reason", "evidence_file"],
                  [[inp["project"], inp["sha"], r["test"], module_label(inp["module"]), r["validity"],
                    r["rule"], r["reason"], evidence_files.get(id(r), "")]
                   for inp, r in cand if r["tool"] == tool])
    write_csv(os.path.join(OUT, "Sanskriti_Tiwari_per_project.csv"),
              ["project_name", "sha", "module", "build", "jdk", "idflakies_run", "nondex_run",
               "idflakies", "nondex", "both", "unique_total", "idflakies_rejected", "nondex_rejected",
               "log_dir", "parse_errors"], per)
    for name, head, rows in (("idflakies", head3, idf_rows), ("nondex", head3, nd_rows),
                             ("both", head4, both_how), ("unique", head4, unique_rows)):
        write_csv(os.path.join(cells, f"Sanskriti_Tiwari_{name}_all.csv"), head, rows)
        write_csv(os.path.join(cells, f"Sanskriti_Tiwari_{name}_new.csv"), head, split_new(rows))

    excluded, counts = {}, None
    if GROUP_IDXS:
        ex_path = os.path.join(FS_INPUT_DIR, "excluded_overlap.csv")
        counts_path = os.path.join(FS_INPUT_DIR, "overlap_counts.json")
        if not (os.path.isfile(ex_path) and os.path.isfile(counts_path)):
            sys.exit(f"missing {ex_path} or {counts_path} (exclude_overlap.py output)")
        for r in csv.DictReader(open(ex_path, encoding="utf-8")):
            excluded[(r["group_idx"], canon(r["test"]))] = r
        counts = json.load(open(counts_path, encoding="utf-8"))
        shutil.copy(ex_path, os.path.join(OUT, "excluded_overlap.csv"))
        shutil.copy(counts_path, os.path.join(OUT, "overlap_counts.json"))

    fs_rows, fs_settings, n_inputs, fs_cand = [], set(), 0, []
    for idx in GROUP_IDXS:
        inp = groups[idx]
        doc = load_result(FS_DIR, idx)
        got = {}
        if doc is not None:
            fs_settings.add(json.dumps(doc.get("settings", {}), sort_keys=True))
            for t in doc.get("tests") or []:
                got[canon(t["test"])] = t
        for raw in inp["tests"].split("|"):
            n_inputs += 1
            t = got.get(canon(raw))
            ex = excluded.get((str(idx), canon(raw)))
            if t is not None and ex is not None:
                sys.exit(f"group {idx} {raw}: excluded by overlap but FlakeSync has a result for it")
            if t is None:
                cls, meth = canon(raw).rsplit(".", 1)
                t = {c: "" for c in FS_COLUMNS}
                t.update({"project": inp["project"], "url": inp["url"], "sha": inp["sha"],
                          "module": inp["module"], "test": f"{cls}#{meth}"})
                if ex is not None:
                    t.update({"status": "excluded_overlap",
                              "note": f"found flaky by {ex['found_by']} in this run (excluded_overlap.csv)"})
                else:
                    t.update({"status": "no_result",
                              "note": "no row in the group's result file" if doc else "no result file for the group"})
            t = dict(t)
            if str(t.get("status", "")).startswith("reproduced"):
                tdir = os.path.join(OUT, t.get("log_dir", ""))
                frow = classify_flakesync(t, tdir, os.path.dirname(tdir))
                t["failure_validity"], t["failure_rule"] = frow["validity"], frow["rule"]
                fs_cand.append(({k: inp[k] for k in ("project", "url", "sha", "module")}, frow))
            if counts is not None and idx in counts.get("groups_without_detection_result", []):
                t["note"] = "; ".join(x for x in (t.get("note", ""),
                                                  "no detection result for this module: overlap not checked") if x)
            t["project"] = inp["project"]
            t["module"] = module_label(inp["module"])
            fs_rows.append([t.get(c, "") for c in FS_COLUMNS])
    if len(fs_rows) != n_inputs:
        sys.exit(f"flakesync rows {len(fs_rows)} != selected input tests {n_inputs}")
    if not FS_EARLIER_NOTE:
        write_csv(os.path.join(OUT, "Sanskriti_Tiwari_flakesync.csv"), FS_COLUMNS, fs_rows)
    evidence_files.update(write_valid_logs(fs_cand))
    cand += fs_cand
    write_validity_csv(cand, evidence_files)
    write_flaky_tests_csv(cand, evidence_files)

    def count_new(rows):
        return sum(1 for r in rows if is_new(r[2]))

    fs_valid_keys = {(inp["project"], inp["sha"], canon(frow["test"]))
                     for inp, frow in fs_cand if frow["validity"] == "valid"}
    all3_rows = sorted(set(both_rows) & fs_valid_keys)
    write_csv(os.path.join(OUT, "Sanskriti_Tiwari_summary.csv"),
              ["metric", "flaky_tests", "new_not_in_idoft"],
              [["iDFlakies", len(idf_rows), count_new(idf_rows)],
               ["NonDex", len(nd_rows), count_new(nd_rows)],
               ["Detected by both", len(both_rows), count_new(both_rows)],
               ["Detected by all three", len(all3_rows), count_new(all3_rows)],
               ["Unique across both", len(unique_rows), count_new(unique_rows)]])

    status_i = FS_COLUMNS.index("status")
    outcomes = Counter(r[status_i] for r in fs_rows)
    builds = Counter(r[3] for r in per)
    validity = Counter((r["tool"], r["validity"]) for _, r in cand)
    lines = [
        "# RIDE flaky-test detection — Sanskriti_Tiwari",
        "",
    ]
    if SOURCE_NOTE:
        lines += [SOURCE_NOTE, ""]
    lines += [
        f"Modules selected for iDFlakies + NonDex: {len(DETECT_IDXS)}. Build results: "
        + ", ".join(f"{k}: {v}" for k, v in sorted(builds.items())) + ".",
        "Detection settings recorded in the results: " + ("; ".join(sorted(settings)) or "not recorded") + ".",
        "",
        "A test counts as flaky only when `scripts/parse_failures.py` marks it `valid`"
        " (see FAILURE_PARSING_REPORT.md). Rejected rows stay in the CSVs with their validity.",
        "",
        "| | Flaky tests | New (not in IDoFT) |",
        "|---|---:|---:|",
        f"| iDFlakies | {len(idf_rows)} | {count_new(idf_rows)} |",
        f"| NonDex | {len(nd_rows)} | {count_new(nd_rows)} |",
        f"| Detected by both | {len(both_rows)} | {count_new(both_rows)} |",
        f"| Detected by all three | {len(all3_rows)} | {count_new(all3_rows)} |",
        f"| Unique across both | {len(unique_rows)} | {count_new(unique_rows)} |",
        "",
        "| Tool | Validity | Rows |",
        "|---|---|---:|",
    ]
    lines += [f"| {t} | {v} | {n} |" for (t, v), n in sorted(validity.items())]
    lines += ["", "## FlakeSync", ""]
    if counts is not None:
        lines += [
            "Tests iDFlakies or NonDex found flaky in this run are removed from the FlakeSync input"
            " (`excluded_overlap.csv`, `overlap_counts.json`).",
            "",
            "| Count | Tests |",
            "|---|---:|",
            f"| N_total | {counts['N_total']} |",
            f"| X = found flaky by iDFlakies or NonDex | {counts['X_idflakies_or_nondex']} |",
            f"| Y = FlakeSync input | {counts['Y_flakesync_input']} |",
            f"| Z = N_total - (X + Y) | {counts['Z']} |",
            f"| NOD tests removed as overlap | {counts['nod_tests_excluded_overlap']} |",
            f"| NOD groups whose module has no detection result (overlap not checked) | "
            f"{len(counts.get('groups_without_detection_result', []))} |",
            f"| NOD tests whose project+SHA had a detection run | "
            f"{counts['nod_tests_whose_project_sha_had_a_detection_run']} of {counts['nod_tests_selected']} |",
            "",
            f"Z is: {counts['Z_is']}.",
            "",
        ]
    if FS_EARLIER_NOTE:
        lines += [FS_EARLIER_NOTE, ""]
    else:
        lines += [
            f"Input: {n_inputs} IDoFT NOD tests in {len(GROUP_IDXS)} module groups.",
            "FlakeSync settings recorded in the results: " + ("; ".join(sorted(fs_settings)) or "none") + ".",
            "",
            "| Status | Tests |",
            "|---|---:|",
        ]
        lines += [f"| {k} | {v} |" for k, v in sorted(outcomes.items(), key=lambda kv: (-kv[1], kv[0]))]
        lines += [f"| **total** | **{sum(outcomes.values())}** |", ""]
        fv = Counter(r["validity"] for _, r in cand if r["tool"] == "FlakeSync")
        lines += ["Reproduced tests whose delayed failure passed rules F1-F4 (a test failure, not a build or "
                  "timeout error): " + (", ".join(f"{k}: {v}" for k, v in sorted(fv.items())) or "none") + ".", ""]
    with open(os.path.join(OUT, "Sanskriti_Tiwari_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    write_parsing_report(cand, evidence_files)
    # The folder handed in (Box) carries the code that parsed and counted the failures.
    os.makedirs(os.path.join(OUT, "code"), exist_ok=True)
    here = os.path.dirname(os.path.abspath(__file__))
    for name in ("parse_failures.py", "merge_ride_outputs.py", "exclude_overlap.py"):
        shutil.copy(os.path.join(here, name), os.path.join(OUT, "code", name))
    print("wrote", OUT, "modules", len(per), "idf", len(idf_rows), "nd", len(nd_rows),
          "fs rows", len(fs_rows), dict(outcomes))


if __name__ == "__main__":
    main()
