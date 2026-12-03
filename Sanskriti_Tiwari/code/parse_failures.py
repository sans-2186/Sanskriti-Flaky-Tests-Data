#!/usr/bin/env python3
"""Decide which iDFlakies / NonDex / FlakeSync results count as flaky tests.

This is the only script that decides whether an iDFlakies, NonDex or FlakeSync
failure is a real test failure. Every test
that any tool output names becomes one candidate row with a validity:

  valid               counted
  build_failure       the module build, or the tool's own compile step, failed
  not_a_test_failure  no surefire / test-result failure for this test after the
                      build, or the failure is a classpath, dependency, compile,
                      plugin, forked-JVM crash or timeout error
  fails_in_clean_run  NonDex only: the test also fails in NonDex's clean run
                      (no shuffling), so NonDex is not what made it fail

Only valid rows are counted; no row is dropped. Legacy mode adds two more:

  log_overwritten     (L1) the older run wrote two SHAs into one log folder, so
                      the logs cannot be tied to this row's SHA
  no_log              (L1) the older run kept no log folder for this row

RULES (id, function that applies it, what it checks)
  B1  build_ok()             install.log exists: try_build installed the module
                             with some JDK (lib_build.sh writes it only on success).
  I1  idf_started()          idflakies.log has "ROUNDS_CALCULATED": iDFlakies got
                             past compiling the project and started test rounds.
  I2  idf_verified()         after that line, idflakies.log has
                             "Verified <test>, status: expected F, got F" with F
                             FAILURE or ERROR: iDFlakies re-ran the failing order
                             and the test failed again as a test result.
  I3  idf_revealed()         when .dtfixingtools was saved: of the two runs
                             flaky-lists.json names (intended and revealed order),
                             one run's result file has the test as FAILURE or
                             ERROR and the other has it as PASS.
  I4  idf_exception()        when .dtfixingtools was saved: the exception printed
                             for the test in test-runs/output/<failing run> is
                             not an infrastructure error (X1).
  N1  nd_started()           nondex.log has a "nondexExecid=" line: NonDex got past
                             compiling and started a surefire execution.
  N2  nd_clean_failure()     the test fails in the clean_ execution (same evidence
                             as N3) -> fails_in_clean_run.
  N3  nd_shuffled_failure()  in a non-clean (shuffled) execution the test has a
                             surefire per-test "<<< FAILURE!" / "<<< ERROR!" line
                             (sf_failure()), or, if that execution printed none for
                             it, an entry under surefire's "Failed tests:" /
                             "Tests in error:" / "Failures:" / "Errors:" summary
                             (sf_summary()), or a <failure>/<error> in a TEST-*.xml.
  N4  nd_exception()         the exception on the line after that surefire line
                             (or the summary message, or the XML type) is not an
                             infrastructure error (X1).
  X1  infra_reason()         rejects: NoClassDefFoundError, ClassNotFoundException,
                             UnsupportedClassVersionError, NoSuchMethodError,
                             NoSuchFieldError, IncompatibleClassChangeError,
                             AbstractMethodError, LinkageError (classpath /
                             dependency); "Unresolved compilation problem"
                             (compile); SurefireBooterForkException,
                             "The forked VM terminated" (plugin / crash);
                             TestTimedOutException, TimeoutException,
                             "timed out after" (timeout); OutOfMemoryError.
  F1  classify_flakesync()   FlakeSync rows with a "reproduced*" status: the
                             group's install.log has BUILD SUCCESS.
  F2  classify_flakesync()   the test passed 10/10 without delay (baseline
                             "eligible"), so the failure needs the delay.
  F3  classify_flakesync()   delayed_failure.txt (from the surefire XML of a
                             delayed run) has a failure/error for the test, and
                             delaylocs.log has "Surefire failed when running tests
                             for <that run> with delay: D".
  F4  classify_flakesync()   that exception is not an infrastructure error (X1).
  R1  idf_pass_count()       Flaky Result of an iDFlakies test: passes / runs over
                             every saved iDFlakies run that ran it. Category OD-Vic
                             if it failed in the revealed order, OD-Brit if in the
                             intended order (I3).
  R2  nd_pass_count()        Flaky Result of a NonDex test: passes / shuffled
                             executions that ran it. Category ID.
  R3  classify_flakesync()   Flaky Result of a FlakeSync test: baseline passes
                             without delay, then the delay it failed with. Category NOD.
  L1  run_legacy()           legacy mode only: the row's project+SHA has no log
                             folder of its own (see log_overwritten / no_log).

Usage
  parse_failures.py module LOG_DIR OUT_JSON name url sha head_sha module build jdk \
      idf_rc idf_sec nd_rc nd_sec idf_rounds idf_timeout nd_runs nd_timeout
      LOG_DIR holds idflakies.log, nondex.log, install.log and the copies
      idflakies-out/ (.dtfixingtools) and nondex-out/ (.nondex) made by run_module.sh.
  parse_failures.py reparse RESULT_JSON LOG_DIR OUT_JSON
      Re-classifies one module JSON of an earlier run with these rules.
  parse_failures.py legacy LOGS_ROOT OLD_IDF_CSV OLD_ND_CSV MODULES_CSV OUT_DIR
      Re-checks the rows of an older run (whose CSVs listed tests without
      evidence) against that run's logs, writing OUT_DIR/<idx>.json.
"""

import csv
import functools
import glob
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

FAIL = {"FAILURE", "ERROR"}
RANK = {"valid": 3, "fails_in_clean_run": 2, "not_a_test_failure": 1, "build_failure": 0,
        "log_overwritten": -1, "no_log": -1}

INFRA = [
    (re.compile(r"\b(?:java\.lang\.)?(NoClassDefFoundError|ClassNotFoundException|UnsupportedClassVersionError|"
                r"NoSuchMethodError|NoSuchFieldError|IncompatibleClassChangeError|AbstractMethodError|LinkageError)\b"),
     "classpath/dependency"),
    (re.compile(r"Unresolved compilation problem"), "compile"),
    (re.compile(r"SurefireBooterForkException|The forked VM terminated|There was an error in the forked process"),
     "plugin/forked JVM crash"),
    (re.compile(r"\b(TestTimedOutException|TimeoutException)\b|timed out after"), "timeout"),
    (re.compile(r"\bOutOfMemoryError\b"), "out of memory"),
]
VERIFIED_RE = re.compile(r"^Verified (\S+), status: expected (\w+), got (\w+)")
# One surefire per-test failure line. Shapes seen in our logs:
#   [ERROR] pkg.Class.method -- Time elapsed: 0.003 s <<< FAILURE!     (surefire 3)
#   [ERROR] pkg.Class.method  Time elapsed: 0.4 s  <<< FAILURE!
#   [ERROR] method(pkg.Class)  Time elapsed: 0.01 s  <<< FAILURE!
#   method(pkg.Class)  Time elapsed: 0.012 sec  <<< ERROR!             (old surefire)
#   method  Time elapsed: 0.6 sec  <<< ERROR!       class from the "Running" line
#   method()  Time elapsed: 0.4 sec  <<< ERROR!     class from the "Running" line
SF_LINE = re.compile(r"^(?:\[ERROR\]\s+)?(?P<n>[\w$.]+?)(?:\[[^\]]*\])?(?:\((?P<c>[\w$.]*)\))?\s+(?:--\s+)?"
                     r"Time elapsed:.*<<<\s+(?P<k>FAILURE|ERROR)!")
RUNNING_RE = re.compile(r"^(?:\[INFO\]\s+)?Running\s+([\w$]+(?:\.[\w$]+)+)\s*$")
# Surefire's end-of-run summary. Only used when a run printed no per-test line
# (old surefire with redirectTestOutputToFile prints only the summary).
# Old surefire puts the first entry on the header line: "Failed tests:   m(pkg.Class): msg".
SUMMARY_HEAD = re.compile(r"^(?:\[ERROR\]\s+)?(?:(Failures|Errors):\s*|(Failed tests|Tests in error):(?P<rest>.*))$")
SUMMARY_OLD = re.compile(r"^(?:\[ERROR\])?\s+(?P<m>[\w$]+)(?:\[[^\]]*\])?\((?P<c>[\w$.]+)\)(?::\s*(?P<msg>.*))?$")
SUMMARY_NEW = re.compile(r"^(?:\[ERROR\])?\s+(?P<c>[\w$]+)\.(?P<m>[\w$]+)(?:\[[^\]]*\])?(?::\d+)?(?:->\S+)*\s*(?P<msg>.*)$")
# Surefire's summary shortens exception names ("NullPointer", "» NoClassDefFound").
INFRA_SHORT = re.compile(r"^(NoClassDefFound|ClassNotFound|UnsupportedClassVersion|NoSuchMethod|NoSuchField|"
                         r"IncompatibleClassChange|AbstractMethod|Linkage|TestTimedOut|Timeout|OutOfMemory|"
                         r"SurefireBooterFork)\b")
TEST_RE = re.compile(r"^[\w$]+(\.[\w$]+)+$")


def canon(t):
    return (t or "").strip().replace("#", ".").split("(")[0].split("[")[0].strip()


@functools.lru_cache(maxsize=2)
def read_lines(path):
    """Lines of a text file (cached: one module's rows re-read the same large logs; callers must not modify)."""
    if not os.path.isfile(path):
        return []
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def find_files(root, match):
    """Files under root whose name passes match(name). (glob's ** skips .dtfixingtools / .nondex.)"""
    out = []
    for d, _, names in os.walk(root):
        out += [os.path.join(d, n) for n in names if match(n)]
    return sorted(out)


def ev(path, i, text):
    return f"{os.path.basename(path)}:{i + 1}: {text.strip()[:300]}"


def infra_reason(text):
    """X1."""
    for rx, why in INFRA:
        if text and rx.search(text):
            return why
    short = INFRA_SHORT.match(re.sub(r"^»\s*", "", (text or "").strip()))
    if short:
        return f"{short.group(1)} (surefire summary)"
    return None


def sf_failure(line, running):
    """Test name ("pkg.Class.method") and FAILURE/ERROR of a surefire per-test failure line."""
    m = SF_LINE.match(line)
    if not m:
        return None
    name, cls = m.group("n"), m.group("c")
    if cls:
        test = f"{cls}.{name}"
    elif "." in name:
        test = name
    elif running:
        test = f"{running}.{name}"
    else:
        return None
    return canon(test), m.group("k")


def sf_summary(lines, start, end):
    """[(line index, (simple class, method), full class or None, message, kind)] from summary blocks."""
    out = []
    i = start
    while i < end:
        h = SUMMARY_HEAD.match(lines[i])
        i += 1
        if not h:
            continue
        kind = "FAILURE" if (h.group(1) or h.group(2)) in ("Failed tests", "Failures") else "ERROR"
        entries = [(i - 1, "  " + h.group("rest").strip())] if (h.group("rest") or "").strip() else []
        while i < end and lines[i].strip() and not re.match(r"^(\[\w+\]\s*)?Tests run:", lines[i]) \
                and not SUMMARY_HEAD.match(lines[i]):
            entries.append((i, lines[i]))
            i += 1
        for k, text in entries:
            m = SUMMARY_OLD.match(text)
            if m:
                full = m.group("c")
                out.append((k, (full.split(".")[-1], m.group("m")), full, m.group("msg") or "", kind))
            else:
                m = SUMMARY_NEW.match(text)
                if m:
                    out.append((k, (m.group("c"), m.group("m")), None, m.group("msg") or "", kind))
    return out


def build_ok(log_dir):
    """B1."""
    return os.path.isfile(os.path.join(log_dir, "install.log"))


# ---------------------------------------------------------------- iDFlakies

class IdfContext:
    def __init__(self, log_dir):
        self.log_dir = log_dir
        self.log = os.path.join(log_dir, "idflakies.log")
        self.lines = read_lines(self.log)
        self.out = os.path.join(log_dir, "idflakies-out")
        self.saved = os.path.isdir(self.out)
        self.dts = {}
        self.listed = {}
        self.failing_order = {}
        self.pass_counts = None
        for path in find_files(self.out, lambda n: n == "flaky-lists.json"):
            with open(path, encoding="utf-8") as f:
                for item in json.load(f).get("dts") or []:
                    self.dts.setdefault(canon(item.get("name")), []).append((path, item))
        for path in [p for p in find_files(self.out, lambda n: n == "list.txt")
                     if os.path.basename(os.path.dirname(p)) == "detection-results"]:
            for line in read_lines(path):
                if TEST_RE.match(canon(line)):
                    self.listed.setdefault(canon(line), path)

    def candidates(self):
        return sorted(set(self.dts) | set(self.listed))


def idf_started(ctx):
    """I1: index of the ROUNDS_CALCULATED line, or None."""
    return next((i for i, l in enumerate(ctx.lines) if "ROUNDS_CALCULATED" in l), None)


def idf_verified(ctx, start, test):
    """I2: Verified lines after `start` where the test failed as expected."""
    hits = []
    for i in range(start + 1, len(ctx.lines)):
        m = VERIFIED_RE.match(ctx.lines[i])
        if m and canon(m.group(1)) == test and m.group(2) in FAIL and m.group(3) in FAIL:
            hits.append(i)
    return hits


def idf_revealed(ctx, test):
    """I3: (ok, evidence, run_dir, run_id of the failing run). ok is None when nothing was saved.
    iDFlakies records two orders: "intended" and "revealed". Either one may be the failing
    one (a victim fails in the revealed order, a brittle test in the intended order)."""
    if not ctx.saved:
        return None, [], None, None

    def result_of(runs, run_id):
        res_path = os.path.join(runs, "results", run_id or "")
        if not os.path.isfile(res_path):
            return None, res_path
        with open(res_path, encoding="utf-8") as f:
            return ((json.load(f).get("results") or {}).get(test) or {}).get("result"), res_path

    for path, item in ctx.dts.get(test, []):
        runs = os.path.join(os.path.dirname(os.path.dirname(path)), "test-runs")
        sides = {s: item.get(s) or {} for s in ("intended", "revealed")}
        got = {s: result_of(runs, v.get("testRunId")) for s, v in sides.items()}
        for bad, good in (("revealed", "intended"), ("intended", "revealed")):
            if got[bad][0] in FAIL and got[good][0] == "PASS":
                run_id = sides[bad].get("testRunId", "")
                ctx.failing_order[test] = bad
                return True, [f"{os.path.relpath(got[bad][1], ctx.log_dir)}: {test} result={got[bad][0]} ({bad} order)",
                              f"{os.path.relpath(got[good][1], ctx.log_dir)}: {test} result=PASS ({good} order)",
                              ], runs, run_id
    return False, [], None, None


def idf_pass_count(ctx, test):
    """R1: (passed, runs) over every saved iDFlakies run (test-runs/results/*) that ran the test."""
    if ctx.pass_counts is None:
        ctx.pass_counts = {}
        for path in find_files(ctx.out, lambda n: True):
            if os.path.basename(os.path.dirname(path)) != "results" or "test-runs" not in path:
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    results = json.load(f).get("results") or {}
            except (OSError, ValueError):
                continue
            for name, res in results.items():
                if (res or {}).get("result"):
                    c = ctx.pass_counts.setdefault(name, [0, 0])
                    c[1] += 1
                    c[0] += res["result"] == "PASS"
    return tuple(ctx.pass_counts.get(test, (0, 0)))


def idf_exception(runs, run_id, test):
    """I4: (header line, excerpt lines, path) of the test's exception in the run output."""
    path = os.path.join(runs or "", "output", run_id or "")
    lines = read_lines(path)
    cls, method = test.rsplit(".", 1)
    frames = [f"at {cls}.{method}("]
    # Async tests (e.g. Vert.x) fail on another thread, so the test method is not in the
    # trace; the result file still records the top frame of the test's exception.
    try:
        with open(os.path.join(runs or "", "results", run_id or ""), encoding="utf-8") as f:
            top = (json.load(f)["results"].get(test) or {}).get("stackTrace") or []
        if top:
            frames.append(f"at {top[0]['declaringClass']}.{top[0]['methodName']}(")
    except (OSError, ValueError, KeyError):
        pass
    for frame in frames:
        for i, line in enumerate(lines):
            if frame in line:
                j = i
                while j > 0 and (lines[j].startswith(("\t", " ")) or lines[j].startswith("Caused by")):
                    j -= 1
                return lines[j], lines[j:i + 1][:15], path
    return None, [], path


def classify_idf(ctx, test, build):
    row = {"tool": "iDFlakies", "test": test, "evidence": [], "excerpt": []}
    row["source"] = "flaky-lists.json" if test in ctx.dts else ("list.txt" if test in ctx.listed else "old CSV")
    if not build:
        return {**row, "validity": "build_failure", "rule": "B1", "reason": "module install failed"}
    start = idf_started(ctx)
    if start is None:
        return {**row, "validity": "build_failure", "rule": "I1",
                "reason": "idflakies.log has no ROUNDS_CALCULATED line (tool never ran tests)"}
    hits = idf_verified(ctx, start, test)
    if not hits:
        return {**row, "validity": "not_a_test_failure", "rule": "I2",
                "reason": "no 'Verified ... expected FAILURE/ERROR, got FAILURE/ERROR' line for this test"}
    evidence = [ev(ctx.log, start, ctx.lines[start])] + [ev(ctx.log, i, ctx.lines[i]) for i in hits[:3]]
    excerpt = [ctx.lines[start]] + [ctx.lines[i] for i in hits]
    ok, rev_ev, runs, run_id = idf_revealed(ctx, test)
    if ok is False:
        return {**row, "validity": "not_a_test_failure", "rule": "I3", "evidence": evidence,
                "reason": "result files do not show the test failing in one order and passing in the other"}
    rules = "B1,I1,I2"
    note = ".dtfixingtools not saved by this run; I3/I4 not checked"
    if ok:
        evidence += rev_ev
        header, exc, out_path = idf_exception(runs, run_id, test)
        if header is not None:
            why = infra_reason("\n".join(exc))
            evidence.append(f"{os.path.relpath(out_path, ctx.log_dir)}: {header.strip()[:300]}")
            excerpt += ["", f"--- {os.path.relpath(out_path, ctx.log_dir)}"] + exc
            if why:
                return {**row, "validity": "not_a_test_failure", "rule": "I4", "evidence": evidence,
                        "reason": f"exception is {why}: {header.strip()[:200]}"}
            rules, note = "B1,I1,I2,I3,I4", ""
        else:
            rules, note = "B1,I1,I2,I3", "exception text for the test not found in the run output; I4 not checked"
    return {**row, "validity": "valid", "rule": rules, "reason": note, "evidence": evidence, "excerpt": excerpt}


# ---------------------------------------------------------------- NonDex

def nondex_exec_id(path):
    """The folder right under .nondex/ (TestNG reports sit one level deeper, in junitreports/)."""
    parts = path.replace(os.sep, "/").split("/")
    return parts[parts.index(".nondex") + 1] if ".nondex" in parts else os.path.basename(os.path.dirname(path))


class NdContext:
    def __init__(self, log_dir):
        self.log_dir = log_dir
        self.log = os.path.join(log_dir, "nondex.log")
        self.lines = read_lines(self.log)
        self.segments = []
        for i, line in enumerate(self.lines):
            if line.startswith("nondexExecid="):
                self.segments.append([line.split("=", 1)[1].strip(), i, len(self.lines)])
        for a, b in zip(self.segments, self.segments[1:]):
            a[2] = b[1]
        self.fails = {}
        self.summary = []
        for exec_id, s, e in self.segments:
            running = None
            for i in range(s, e):
                r = RUNNING_RE.match(self.lines[i])
                if r:
                    running = r.group(1)
                    continue
                hit = sf_failure(self.lines[i], running)
                if hit:
                    nxt = next((self.lines[k] for k in range(i + 1, min(i + 4, e)) if self.lines[k].strip()), "")
                    self.fails.setdefault(hit[0], []).append((exec_id, i, nxt))
            self.summary += [(exec_id,) + x for x in sf_summary(self.lines, s, e)]

        self.xml = {}
        self.ran = {}
        self.failure_files = {}
        self.errors = []
        out = os.path.join(log_dir, "nondex-out")
        for path in find_files(out, lambda n: n.startswith("TEST-") and n.endswith(".xml")):
            exec_id = nondex_exec_id(path)
            try:
                root = ET.parse(path).getroot()
            except ET.ParseError as e:
                self.errors.append(f"{os.path.relpath(path, log_dir)}: {e}")
                continue
            for tc in root.iter("testcase"):
                self.ran.setdefault(f"{tc.get('classname')}.{canon(tc.get('name'))}", set()).add(exec_id)
                el = tc.find("failure")
                if el is None:
                    el = tc.find("error")
                if el is not None:
                    t = f"{tc.get('classname')}.{canon(tc.get('name'))}"
                    self.xml.setdefault(t, []).append((exec_id, path, el.get("type", ""), el.get("message", "") or ""))
        for path in find_files(out, lambda n: n == "failures"):
            exec_id = nondex_exec_id(path)
            for line in read_lines(path):
                if TEST_RE.match(canon(line)):
                    self.failure_files.setdefault(canon(line), []).append((exec_id, path))
        self.across = {}
        blocks = [i for i, l in enumerate(self.lines) if "Across all seeds:" in l]
        self.finished = bool(blocks) and (not self.segments or blocks[-1] > self.segments[-1][1])
        # A multi-module run prints one "Across all seeds:" block per module.
        for start in blocks:
            for i in range(start + 1, len(self.lines)):
                n = canon(re.sub(r"^\[INFO\]\s*", "", self.lines[i]))
                if not n:
                    continue
                if not TEST_RE.match(n):
                    break
                self.across[n] = i

    def summary_hits(self, test):
        """Summary entries for test (only matched when it has no per-test line in that execution)."""
        cls, meth = test.rsplit(".", 1)
        out = []
        for exec_id, i, (short, m), full, msg, kind in self.summary:
            if m != meth or short != cls.split(".")[-1] or (full and full != cls):
                continue
            if any(e == exec_id for e, _, _ in self.fails.get(test, [])):
                continue
            out.append((exec_id, i, msg))
        return out

    def candidates(self):
        return sorted(set(self.across) | set(self.failure_files))


def is_clean(exec_id):
    return exec_id.startswith("clean_")


def nd_started(ctx):
    """N1."""
    return bool(ctx.segments)


def nd_clean_failure(ctx, test):
    """N2: evidence of a failure in the clean execution."""
    hits = [ev(ctx.log, i, ctx.lines[i]) for e, i, _ in ctx.fails.get(test, []) + ctx.summary_hits(test)
            if is_clean(e)]
    hits += [f"{os.path.relpath(p, ctx.log_dir)}: {t}: {m[:200]}" for e, p, t, m in ctx.xml.get(test, []) if is_clean(e)]
    return hits


def nd_shuffled_failure(ctx, test):
    """N3: [(exec_id, line index or None, exception text, evidence)] in non-clean executions."""
    hits = [(e, i, nxt, ev(ctx.log, i, ctx.lines[i]))
            for e, i, nxt in ctx.fails.get(test, []) + ctx.summary_hits(test) if not is_clean(e)]
    hits += [(e, None, f"{t}: {m}", f"{os.path.relpath(p, ctx.log_dir)}: {t}: {m[:200]}")
             for e, p, t, m in ctx.xml.get(test, []) if not is_clean(e)]
    return hits


def nd_pass_count(ctx, test):
    """R2: (passed, runs) over shuffled executions. From the TEST-*.xml files when saved,
    otherwise every shuffled execution in nondex.log counts as a run of the test."""
    failed = {e for e, _, _ in ctx.fails.get(test, []) + ctx.summary_hits(test) if not is_clean(e)}
    failed |= {e for e, _, _, _ in ctx.xml.get(test, []) if not is_clean(e)}
    ran = {e for e in ctx.ran.get(test, set()) if not is_clean(e)}
    if not ran:
        ran = {e for e, _, _ in ctx.segments if not is_clean(e)}
    ran |= failed
    return len(ran) - len(failed), len(ran)


def nd_exception(hits):
    """N4: first infrastructure reason among the failures, or None."""
    for _, _, exc, _ in hits:
        why = infra_reason(exc)
        if why:
            return why, exc
    return None, ""


def classify_nd(ctx, test, build):
    src = "Across all seeds" if test in ctx.across else (
        "clean-run failures file" if any(is_clean(e) for e, _ in ctx.failure_files.get(test, []))
        else ("failures file" if test in ctx.failure_files else "old CSV"))
    row = {"tool": "NonDex", "test": test, "source": src, "evidence": [], "excerpt": []}
    if not build:
        return {**row, "validity": "build_failure", "rule": "B1", "reason": "module install failed"}
    if not nd_started(ctx):
        return {**row, "validity": "build_failure", "rule": "N1",
                "reason": "nondex.log has no nondexExecid= line (tool never ran tests)"}
    clean = nd_clean_failure(ctx, test)
    if clean:
        return {**row, "validity": "fails_in_clean_run", "rule": "N2", "evidence": clean[:3],
                "reason": "test also fails in NonDex's clean (unshuffled) execution"}
    hits = nd_shuffled_failure(ctx, test)
    if not hits:
        return {**row, "validity": "not_a_test_failure", "rule": "N3",
                "reason": "no surefire FAILURE/ERROR for this test in a shuffled NonDex execution"}
    evidence = [h[3] for h in hits[:3]]
    why, exc = nd_exception(hits)
    if why:
        return {**row, "validity": "not_a_test_failure", "rule": "N4", "evidence": evidence,
                "reason": f"exception is {why}: {exc.strip()[:200]}"}
    excerpt = []
    for e, i, _, _ in hits:
        if i is not None:
            seg_end = next(s[2] for s in ctx.segments if s[0] == e)
            excerpt = [f"nondexExecid={e}"] + ctx.lines[i:min(i + 15, seg_end)]
            break
    if not excerpt:
        excerpt = [h[3] for h in hits]
    note = "" if ctx.finished else "NonDex stopped before its final summary (time limit); failure printed before that"
    return {**row, "validity": "valid", "rule": "B1,N1,N3,N4", "reason": note, "evidence": evidence,
            "excerpt": excerpt}


# ---------------------------------------------------------------- FlakeSync

def classify_flakesync(fs_row, test_dir, group_dir):
    """F1-F4 for one FlakeSync row whose status starts with "reproduced".
    test_dir holds delayed_failure.txt and delaylocs.log; group_dir holds install.log."""
    test = fs_row["test"].replace("#", ".")
    row = {"tool": "FlakeSync", "test": test, "source": f"status {fs_row['status']}", "evidence": [], "excerpt": []}
    install = os.path.join(group_dir, "install.log")
    ok_lines = [i for i, l in enumerate(read_lines(install)) if "BUILD SUCCESS" in l]
    if fs_row.get("build") != "install ok" or not ok_lines:
        return {**row, "validity": "build_failure", "rule": "F1", "reason": "no BUILD SUCCESS in install.log"}
    row["evidence"].append(ev(install, ok_lines[-1], "BUILD SUCCESS"))
    if fs_row.get("baseline_class") != "eligible":
        return {**row, "validity": "not_a_test_failure", "rule": "F2",
                "reason": f"baseline without delay was {fs_row.get('baseline_class')}, not 10/10 pass"}
    row["evidence"].append(f"baseline: {fs_row.get('baseline_pass')}/{fs_row.get('baseline_runs')} passed without delay")
    failure = read_lines(os.path.join(test_dir, "delayed_failure.txt"))
    info = dict(l.split(": ", 1) for l in failure[:6] if ": " in l)
    dl = os.path.join(test_dir, "delaylocs.log")
    dl_lines = read_lines(dl)
    marker = next((i for i, l in enumerate(dl_lines)
                   if "Surefire failed when running tests for " + info.get("execution", "?") in l), None)
    if not info.get("type") or marker is None:
        return {**row, "validity": "not_a_test_failure", "rule": "F3", "evidence": row["evidence"],
                "reason": "no surefire failure of the test recorded for a delayed run"}
    row["evidence"] += [ev(dl, marker, dl_lines[marker]),
                        f"delayed_failure.txt: {info.get('kind')} {info['type']}: {info.get('message', '')[:200]}"]
    row["excerpt"] = [f"--- delaylocs.log line {marker + 1}", dl_lines[marker], "", "--- delayed_failure.txt"] + failure[:20]
    why = infra_reason(f"{info['type']}: {info.get('message', '')}")
    if why:
        return {**row, "validity": "not_a_test_failure", "rule": "F4", "reason": f"exception is {why}: {info['type']}"}
    return {**row, "validity": "valid", "rule": "F1,F2,F3,F4", "reason": "", "category": "NOD",
            "flaky_result": f"pass {fs_row.get('baseline_pass')}/{fs_row.get('baseline_runs')} without delay; "
                            f"failed with delay {info.get('delay', '')}"}


# ---------------------------------------------------------------- outputs

EV_LINE = re.compile(r"^(idflakies\.log|nondex\.log):(\d+): ")


def fill_excerpt(row, log_dir):
    """Rejected rows get the log lines around their first evidence line, so they can be checked."""
    if row["excerpt"] or not row["evidence"]:
        return row
    m = EV_LINE.match(row["evidence"][0])
    if m:
        lines = read_lines(os.path.join(log_dir, m.group(1)))
        n = int(m.group(2)) - 1
        run = next((lines[k] for k in range(n, -1, -1) if lines[k].startswith("nondexExecid=")), None)
        row["excerpt"] = ([f"--- {m.group(1)} line {n + 1}"] + ([run, "..."] if run else [])
                          + lines[max(n - 1, 0):n + 8])
    else:
        row["excerpt"] = list(row["evidence"])
    return row


def module_doc(log_dir, meta, idf_names=None, nd_names=None):
    """Classify every candidate of one module. *_names override the candidate lists (legacy)."""
    build = build_ok(log_dir)
    ictx, nctx = IdfContext(log_dir), NdContext(log_dir)
    rows = [classify_idf(ictx, t, build) for t in (ictx.candidates() if idf_names is None else idf_names)]
    rows += [classify_nd(nctx, t, build) for t in (nctx.candidates() if nd_names is None else nd_names)]
    rows = [fill_excerpt(r, log_dir) for r in rows]
    for r in rows:
        if r["validity"] != "valid":
            continue
        if r["tool"] == "iDFlakies":
            p, n = idf_pass_count(ictx, r["test"])
            side = ictx.failing_order.get(r["test"])
            r["category"] = {"revealed": "OD-Vic", "intended": "OD-Brit"}.get(side, "OD")
        else:
            p, n = nd_pass_count(nctx, r["test"])
            r["category"] = "ID"
        r["flaky_result"] = f"pass {p}/{n}" if n else ""
    return {
        **meta,
        "log_dir": log_dir,
        "parse_errors": nctx.errors,
        "candidates": rows,
        "idflakies": sorted(r["test"] for r in rows if r["tool"] == "iDFlakies" and r["validity"] == "valid"),
        "nondex": sorted(r["test"] for r in rows if r["tool"] == "NonDex" and r["validity"] == "valid"),
    }


def run_module(argv):
    (log_dir, out, name, url, sha, head_sha, module, build, jdk, idf_rc, idf_sec, nd_rc, nd_sec,
     idf_rounds, idf_timeout, nd_runs, nd_timeout) = argv

    def run_note(rc, sec):
        return f"rc={rc} seconds={sec}" if rc != "" else ""

    meta = {
        "project": name, "url": url, "sha": sha, "checked_out_sha": head_sha, "module": module,
        "build": build, "jdk": jdk,
        "settings": {"idflakies_rounds": idf_rounds, "idflakies_timeout_s": idf_timeout,
                     "nondex_runs": nd_runs, "nondex_timeout_s": nd_timeout},
        "idflakies_run": run_note(idf_rc, idf_sec), "nondex_run": run_note(nd_rc, nd_sec),
    }
    doc = module_doc(log_dir, meta)
    with open(out, "w") as f:
        json.dump(doc, f, indent=2)
    print(f"{name} module={module or '<root>'} build={build} jdk={jdk} "
          f"idf valid={len(doc['idflakies'])} nd valid={len(doc['nondex'])} candidates={len(doc['candidates'])}")


def run_reparse(argv):
    """Re-classify a module JSON from an earlier run with this version of the rules."""
    result_json, log_dir, out = argv
    with open(result_json) as f:
        old = json.load(f)
    meta = {k: v for k, v in old.items() if k not in ("log_dir", "parse_errors", "candidates", "idflakies", "nondex")}
    with open(out, "w") as f:
        json.dump(module_doc(log_dir, meta), f, indent=2)


def run_legacy(argv):
    """Older runs named log folders <project>__<module>, so two inputs of one project and
    module at different SHAs wrote into the same folder. Rows of those inputs get
    validity log_overwritten instead of a guess."""
    logs_root, old_idf, old_nd, modules_csv, out_dir = argv
    os.makedirs(out_dir, exist_ok=True)
    inputs = list(csv.DictReader(open(modules_csv, encoding="utf-8")))

    def old_slug(r):
        return r["project"].replace("/", "__") + "__" + (r["module"].replace("/", "@") or "root")

    slug_count = {}
    for r in inputs:
        slug_count[old_slug(r)] = slug_count.get(old_slug(r), 0) + 1
    docs, usable = {}, {}
    for r in inputs:
        d = os.path.join(logs_root, old_slug(r))
        shared = slug_count[old_slug(r)] > 1
        if not os.path.isdir(d):
            build, d = "no log folder", ""
        elif shared:
            build = "log folder shared with another SHA"
        else:
            build = "install ok" if build_ok(d) else "install failed"
            usable[r["idx"]] = d
        meta = {"project": r["project"], "url": r["url"], "sha": r["sha"], "checked_out_sha": "",
                "module": r["module"], "build": build, "jdk": "", "settings": {},
                "idflakies_run": "", "nondex_run": ""}
        docs[r["idx"]] = module_doc(d, meta, [], []) if d else {**meta, "log_dir": "", "parse_errors": [],
                                                                  "candidates": []}
    by_proj = {}
    for r in inputs:
        by_proj.setdefault((r["project"], r["sha"]), []).append(r)
    # The old CSVs list tests per project+SHA, not per module: attach each test to the
    # module of that project whose logs give it the best validity.
    for tool, path, cls in (("iDFlakies", old_idf, classify_idf), ("NonDex", old_nd, classify_nd)):
        tests = {}
        for r in csv.DictReader(open(path, encoding="utf-8")):
            tests.setdefault((r["project_name"], r["sha"]), set()).add(canon(r["flaky_tests"]))
        for key, names in tests.items():
            mods = by_proj.get(key, [])
            if not mods:
                sys.exit(f"old CSV row {key} matches no input module")
            for t in sorted(names):
                best = None
                for r in mods:
                    if r["idx"] not in usable:
                        continue
                    d = usable[r["idx"]]
                    row = cls(IdfContext(d) if tool == "iDFlakies" else NdContext(d), t, build_ok(d))
                    row["source"] = "old CSV"
                    fill_excerpt(row, d)
                    if best is None or RANK[row["validity"]] > RANK[best[1]["validity"]]:
                        best = (r["idx"], row)
                if best is None:
                    shared = any(docs[r["idx"]]["build"] == "log folder shared with another SHA" for r in mods)
                    best = (mods[0]["idx"], {
                        "tool": tool, "test": t, "source": "old CSV", "evidence": [], "excerpt": [],
                        "validity": "log_overwritten" if shared else "no_log", "rule": "L1",
                        "reason": ("this project+SHA's log folder was shared with another SHA" if shared
                                   else "no log folder for this project+SHA")})
                docs[best[0]]["candidates"].append(best[1])
    for idx, doc in docs.items():
        doc["idflakies"] = sorted(r["test"] for r in doc["candidates"] if r["tool"] == "iDFlakies" and r["validity"] == "valid")
        doc["nondex"] = sorted(r["test"] for r in doc["candidates"] if r["tool"] == "NonDex" and r["validity"] == "valid")
        with open(os.path.join(out_dir, f"{idx}.json"), "w") as f:
            json.dump(doc, f, indent=2)
    print(f"legacy: wrote {len(docs)} module files to {out_dir}")


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "module":
        run_module(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "reparse":
        run_reparse(sys.argv[2:])
    elif len(sys.argv) > 1 and sys.argv[1] == "legacy":
        run_legacy(sys.argv[2:])
    else:
        sys.exit(__doc__)
