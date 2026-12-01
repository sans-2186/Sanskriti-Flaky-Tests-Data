#!/usr/bin/env python3
"""FlakeSync on IDoFT NOD tests of one module, after a 10-run baseline.

Called by run_flakesync_nod.sh once the module is cloned, checked out and
installed. Every value written comes from a log, a surefire XML report or a
FlakeSync output file of this run. A stage that did not run is left blank.

Per test:
  1. baseline: BASELINE_RUNS x `mvn test -Dtest=<test>` in the module, same JDK.
     eligible = passes every run; flaky_without_delay = passes and fails;
     setup_or_deterministic_failure = never passes (fails or never runs);
     baseline_incomplete = passes, never fails, but some runs did not run it.
  2. eligible only: concurrentfind, delaylocs, then (if reproduced) deltadebug,
     critsearch, barrierpointsearch, patch. FlakeSync writes the test's
     surefire XML for every delayed run to .flakesync/<executionId>/.
     reproduced = eligible + non-empty Locations.txt + the test failed in a
     delaylocs run (message saved to delayed_failure.txt).
  3. patch verification: a .patch file with a hunk is applied, the module is
     recompiled and the test runs VERIFY_RUNS times with the delay that made it
     fail, injected the way delaylocs does (agent on -DargLine). The same replay
     must first fail on the unpatched code, or the result is "not verified".
"""

import glob
import json
import os
import re
import shutil
import subprocess
import time
import traceback
import xml.etree.ElementTree as ET

E = os.environ
CLONE = E["FS_CLONE"]
MODULE = E["FS_MODULE"]
MODULE_DIR = os.path.join(CLONE, MODULE) if MODULE not in ("", ".") else CLONE
POM = os.path.join(MODULE_DIR, "pom.xml")
JAVA_HOME = E["FS_JAVA_HOME"]
GROUP_DIR = E["FS_GROUP_DIR"]
OUT = E["FS_OUT"]
PLUGIN = E["FS_PLUGIN"]
SKIP = [s for s in E["FS_SKIP"].split("\n") if s]
GOAL_TIMEOUT = int(E["FS_GOAL_TIMEOUT"])
RUN_TIMEOUT = int(E["FS_RUN_TIMEOUT"])
BASELINE_RUNS = int(E["FS_BASELINE_RUNS"])
VERIFY_RUNS = int(E["FS_VERIFY_RUNS"])
CORE_JAR = os.path.join(E["FS_M2_REPO"], "edu/utexas/ece/flakesync-core/1.0-SNAPSHOT/flakesync-core-1.0-SNAPSHOT.jar")
FS_DIR = os.path.join(MODULE_DIR, ".flakesync")
REPORTS = os.path.join(MODULE_DIR, "target", "surefire-reports")

GROUP = {
    "project": E["FS_NAME"], "url": E["FS_URL"], "sha": E["FS_SHA"],
    "checked_out_sha": E["FS_HEAD_SHA"], "module": MODULE, "jdk": E["FS_JDK"],
    "build": E["FS_BUILD"],
}
MOJO_MARKER = {
    "concurrentfind": "Running FindTestsRunMojo",
    "delaylocs": "Running RunWithDelaysMojo",
    "deltadebug": "Running DeltaDebugMojo",
    "critsearch": "Running CritSearchMojo",
    "barrierpointsearch": "Running BarrierPointSearchMojo",
    "patch": "Running PatchingMojo",
}
STAGES = ["concurrentfind", "delaylocs", "deltadebug", "critsearch", "barrierpointsearch", "patch"]
COLUMNS = [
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
]
# PatchingMojo prints caught IOExceptions (e.g. FileAlreadyExistsException when the
# critical and barrier points share a file) and still exits 0.
EXCEPTION_RE = re.compile(r"^(?:\[\w+\]\s*)?(?:[\w$]+\.)+[\w$]*(?:Exception|Error)\b.*$|^Error generating patch.*$", re.M)


def env_for_jdk():
    env = dict(os.environ)
    env["JAVA_HOME"] = JAVA_HOME
    env["PATH"] = os.path.join(JAVA_HOME, "bin") + os.pathsep + env["PATH"]
    return env


def mvn(args, log, timeout):
    cmd = ["timeout", str(timeout), "mvn", "-B", *SKIP, "-f", POM, *args]
    t0 = time.time()
    with open(log, "w") as f:
        f.write(f"cwd: {MODULE_DIR}\nJAVA_HOME: {JAVA_HOME}\ncmd: {' '.join(cmd)}\n\n")
        f.flush()
        rc = subprocess.run(cmd, cwd=MODULE_DIR, env=env_for_jdk(), stdout=f,
                            stderr=subprocess.STDOUT).returncode
        f.write(f"\n[runner] exit code {rc} after {int(time.time() - t0)}s\n")
    return rc


def read(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def count_lines(path, delay_first=False):
    """Entries in a FlakeSync output file. '#' lines are headers (BarrierPoints.csv).
    Locations*.txt start with the delay value (Agent.java:307, DeltaDebugMojo:92), which is not a location."""
    if not os.path.isfile(path):
        return None
    lines = [ln.strip() for ln in read(path).splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
    if delay_first and lines and lines[0].isdigit():
        lines = lines[1:]
    return len(lines)


def name_matches(name, method):
    return name == method or re.match(re.escape(method) + r"[(\[{ ]", name or "") is not None


def test_outcome(report_dir, cls, method):
    """('pass'|'fail'|'not_run', failure dict or None, note)."""
    found, notes = [], []
    for path in sorted(glob.glob(os.path.join(report_dir, "TEST-*.xml"))):
        try:
            root = ET.parse(path).getroot()
        except ET.ParseError as e:
            notes.append(f"unreadable report {os.path.basename(path)}: {e}")
            continue
        for tc in root.iter("testcase"):
            if tc.get("classname") == cls and name_matches(tc.get("name"), method):
                found.append(tc)
    if not found:
        return "not_run", None, "; ".join(notes + ["test not in surefire reports"])
    for tc in found:
        for tag in ("failure", "error", "flakyFailure", "flakyError", "rerunFailure", "rerunError"):
            el = tc.find(tag)
            if el is not None:
                return "fail", {
                    "kind": tag, "type": el.get("type", ""), "message": el.get("message", ""),
                    "trace": (el.text or "")[:6000],
                }, "; ".join(notes)
    if all(tc.find("skipped") is not None for tc in found):
        return "not_run", None, "; ".join(notes + ["test skipped"])
    return "pass", None, "; ".join(notes)


def run_test_once(log, extra, report_copy):
    if os.path.isdir(REPORTS):
        shutil.rmtree(REPORTS)
    rc = mvn(["test", f"-Dtest={TEST_HASH}", "-Dsurefire.failIfNoSpecifiedTests=false",
              "-Dsurefire.rerunFailingTestsCount=0", *extra], log, RUN_TIMEOUT)
    outcome, failure, note = test_outcome(REPORTS, CLS, METHOD)
    if rc == 124:
        note = (note + "; " if note else "") + f"timeout after {RUN_TIMEOUT}s"
        if outcome == "pass":
            outcome = "not_run"
    if os.path.isdir(REPORTS):
        shutil.copytree(REPORTS, report_copy)
    return rc, outcome, failure, note


def repeat(n, sub, extra):
    os.makedirs(sub, exist_ok=True)
    counts = {"pass": 0, "fail": 0, "not_run": 0}
    lines = []
    for i in range(1, n + 1):
        log = os.path.join(sub, f"run-{i:02d}.log")
        rc, outcome, failure, note = run_test_once(log, extra, os.path.join(sub, f"run-{i:02d}-reports"))
        counts[outcome] += 1
        msg = f" failure={failure['type']}: {failure['message'][:200]}" if failure else ""
        lines.append(f"run={i:02d} rc={rc} outcome={outcome}{msg}{' note=' + note if note else ''}")
    with open(os.path.join(sub, "summary.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
        f.write(f"pass={counts['pass']} fail={counts['fail']} not_run={counts['not_run']} runs={n}\n")
    return counts


def stage_state(goal, rc, log):
    text = read(log)
    if rc == 124:
        return "timeout", f"{goal} hit the {GOAL_TIMEOUT}s cap"
    if rc != 0:
        err = next((l for l in text.splitlines() if l.startswith("[ERROR]")), "")
        return "error", f"{goal} exit {rc}: {err[:300]}"
    if MOJO_MARKER[goal] not in text:
        return "error", f"{goal} exit 0 but the log has no '{MOJO_MARKER[goal]}' (plugin did not run)"
    if goal == "concurrentfind" and "Error executing test: The test did not run" in text:
        return "error", "concurrentfind printed 'Error executing test: The test did not run'"
    if goal == "patch":
        m = EXCEPTION_RE.search(text)
        if m:
            return "error", f"patch exit 0 but printed: {m.group(0).strip()[:300]}"
    return "ok", ""


def cleanup_clone(tdir):
    """Restore tracked sources, delete untracked *.orig outside .flakesync, rebuild the module.

    Returns "ok" or a failure description. Everything is logged to cleanup.log.
    """
    log_path = os.path.join(tdir, "cleanup.log")
    problems = []
    with open(log_path, "w") as log:
        def git(*args):
            log.write(f"$ git -C {CLONE} {' '.join(args)}\n")
            log.flush()
            r = subprocess.run(["git", "-C", CLONE, *args], stdout=log, stderr=subprocess.STDOUT)
            log.write(f"exit {r.returncode}\n\n")
            if r.returncode != 0:
                problems.append(f"git {args[0]} exit {r.returncode}")

        log.write("== git status before ==\n")
        git("status", "--porcelain")
        git("checkout", "--", ".")
        untracked = subprocess.run(["git", "-C", CLONE, "ls-files", "--others", "-z"],
                                   capture_output=True, check=True).stdout.decode().split("\0")
        for rel in untracked:
            if rel.endswith(".orig") and "/.flakesync/" not in "/" + rel:
                log.write(f"delete {rel}\n")
                os.remove(os.path.join(CLONE, rel))
        log.write("\n== git status after ==\n")
        git("status", "--porcelain")
    rc = mvn(["clean", "test-compile"], os.path.join(tdir, "cleanup-rebuild.log"), RUN_TIMEOUT)
    if rc != 0:
        problems.append(f"mvn clean test-compile exit {rc} (see cleanup-rebuild.log)")
    return "ok" if not problems else "failed: " + "; ".join(problems)


def exec_dirs():
    return set(glob.glob(os.path.join(FS_DIR, "clean_*")))


def fs_file(rel):
    return os.path.join(FS_DIR, rel)


def copy_out(src, out_dir):
    if src and os.path.exists(src):
        os.makedirs(out_dir, exist_ok=True)
        dst = os.path.join(out_dir, os.path.basename(src))
        if os.path.isdir(src):
            shutil.copytree(src, dst, dirs_exist_ok=True)
        else:
            shutil.copy(src, dst)


def real_patches():
    patch_dir = fs_file("patch")
    real, empty = [], []
    for p in sorted(glob.glob(os.path.join(patch_dir, "*.patch"))):
        (real if re.search(r"^@@ ", read(p), re.M) else empty).append(p)
    return real, empty


def delay_argline(delay):
    return ("-DargLine=-javaagent:" + CORE_JAR + " -Dagentmode=ALL_LOCATIONS"
            f" -Ddelay={delay} -Dconcurrentmethods=./.flakesync/{DOT}-ResultMethods.txt"
            f" -Dwhitelist=./.flakesync/{DOT}-whitelist.txt -D.test={TEST_HASH}")


def verify_patch(patches, delay, tdir):
    """Returns (verification, pass count or None, runs or None, note)."""
    vdir = os.path.join(tdir, "verify")
    os.makedirs(vdir, exist_ok=True)
    arg = [delay_argline(delay)]
    rc, outcome, failure, note = run_test_once(os.path.join(vdir, "control-unpatched.log"), arg,
                                               os.path.join(vdir, "control-unpatched-reports"))
    if outcome != "fail":
        return "not verified", None, None, (f"replaying delay {delay} on unpatched code gave "
                                            f"{outcome} (rc={rc}), so the replay does not reproduce the failure")
    applied = []
    with open(os.path.join(vdir, "apply.log"), "w") as log:
        for p in patches:
            target = next((l[4:].split("\t")[0].strip() for l in read(p).splitlines() if l.startswith("+++ ")), "")
            log.write(f"$ patch --batch --forward --no-backup-if-mismatch {target} {p}\n")
            log.flush()
            r = subprocess.run(["patch", "--batch", "--forward", "--no-backup-if-mismatch", target, p],
                               stdout=log, stderr=subprocess.STDOUT).returncode
            log.write(f"exit {r}\n")
            if not target or r != 0:
                return "not verified", None, None, f"could not apply {os.path.basename(p)} (see verify/apply.log)"
            applied.append(target)
    try:
        if mvn(["test-compile"], os.path.join(vdir, "rebuild.log"), RUN_TIMEOUT) != 0:
            return "not verified", None, None, "rebuild with the patch failed (see verify/rebuild.log)"
        c = repeat(VERIFY_RUNS, os.path.join(vdir, "patched"), arg)
    finally:
        with open(os.path.join(vdir, "revert.log"), "w") as log:
            subprocess.run(["git", "-C", CLONE, "checkout", "--", *applied], stdout=log,
                           stderr=subprocess.STDOUT, check=True)
    ok = c["pass"] == VERIFY_RUNS
    return ("verified" if ok else "not verified"), c["pass"], VERIFY_RUNS, (
        "" if ok else f"patched test passed {c['pass']}/{VERIFY_RUNS} with delay {delay} "
                      f"(fail={c['fail']} not_run={c['not_run']})")


def test_dir(raw):
    cls, method = raw.replace("#", ".").rsplit(".", 1)
    tdir = os.path.join(GROUP_DIR, re.sub(r"[^\w.$-]", "_", f"{cls.rsplit('.', 1)[-1]}.{method}"))
    os.makedirs(tdir, exist_ok=True)
    return tdir


def run_one(raw):
    global TEST_HASH, DOT, CLS, METHOD
    DOT = raw.replace("#", ".")
    CLS, METHOD = DOT.rsplit(".", 1)
    TEST_HASH = f"{CLS}#{METHOD}"
    tdir = test_dir(raw)
    out_dir = os.path.join(tdir, "out")
    row = {c: "" for c in COLUMNS}
    row.update(GROUP)
    row.update({"test": TEST_HASH, "log_dir": tdir})
    t0 = time.time()

    def done(status, note=""):
        row["status"] = status
        row["note"] = note
        row["seconds"] = int(time.time() - t0)
        print(f"{TEST_HASH}: {status}{' (' + note + ')' if note else ''}")
        return row

    if GROUP["build"] != "install ok":
        row["jdk"] = ""
        return done(GROUP["build"].replace(" ", "_"), f"see {GROUP_DIR}/jdk-attempts.log or clone.log")

    b = repeat(BASELINE_RUNS, os.path.join(tdir, "baseline"), [])
    row.update({"baseline_runs": BASELINE_RUNS, "baseline_pass": b["pass"],
                "baseline_fail": b["fail"], "baseline_not_run": b["not_run"]})
    if b["pass"] == BASELINE_RUNS:
        cls = "eligible"
    elif b["pass"] > 0 and b["fail"] > 0:
        cls = "flaky_without_delay"
    elif b["pass"] == 0:
        cls = "setup_or_deterministic_failure"
    else:
        cls = "baseline_incomplete"
    row["baseline_class"] = cls
    if cls != "eligible":
        return done(cls, "see baseline/summary.txt")

    def stage(goal):
        log = os.path.join(tdir, f"{goal}.log")
        rc = mvn([f"{PLUGIN}:{goal}", f"-Dflakesync.testName={TEST_HASH}",
                  "-Dsurefire.failIfNoSpecifiedTests=false"], log, GOAL_TIMEOUT)
        row[f"{goal}_rc"] = rc
        return stage_state(goal, rc, log)

    state, note = stage("concurrentfind")
    cm_file = fs_file(f"{DOT}-ResultMethods.txt")
    copy_out(cm_file, out_dir)
    if state != "ok":
        return done(f"concurrentfind_{state}", note)
    n = count_lines(cm_file)
    if n is None:
        return done("concurrentfind_no_output", f"{cm_file} was not written")
    row["concurrent_methods"] = n
    if n == 0:
        return done("no_concurrent_methods")

    before = exec_dirs()
    state, note = stage("delaylocs")
    dl_log = read(os.path.join(tdir, "delaylocs.log"))
    loc_file = fs_file(f"{DOT}-Locations.txt")
    copy_out(loc_file, out_dir)
    copy_out(fs_file(f"{DOT}-whitelist.txt"), out_dir)
    if state != "ok":
        return done(f"delaylocs_{state}", note)
    locs = count_lines(loc_file, delay_first=True)
    row["delay_locations"] = "" if locs is None else locs
    failed_delay = {m.group(1): m.group(2) for m in re.finditer(
        r"Surefire failed when running tests for (\S+) with delay: (\d+)", dl_log)}
    failure = None
    for d in sorted(exec_dirs() - before, key=os.path.getmtime):
        outcome, f, _ = test_outcome(d, CLS, METHOD)
        if outcome == "fail":
            failure = (os.path.basename(d), failed_delay.get(os.path.basename(d), ""), f)
            copy_out(d, os.path.join(out_dir, "delayed-failure-reports"))
            break
    if failure is None:
        return done("not_reproduced", f"no delaylocs run recorded a failure of the test; "
                                      f"{len(exec_dirs() - before)} delayed runs")
    exec_id, delay, f = failure
    row["failing_delay"] = delay
    row["delayed_failure"] = f"{f['type']}: {f['message']}"[:300]
    with open(os.path.join(tdir, "delayed_failure.txt"), "w") as fh:
        fh.write(f"execution: {exec_id}\ndelay: {delay}\nkind: {f['kind']}\ntype: {f['type']}\n"
                 f"message: {f['message']}\n\n{f['trace']}\n")
    if not locs:
        return done("delayed_failure_without_locations", f"{loc_file} is missing or empty")
    if not delay:
        return done("reproduced_delay_unknown", f"no 'Surefire failed ... {exec_id} with delay' line in delaylocs.log")

    for goal, rel, col in (("deltadebug", f"{DOT}-Locations_minimized.txt", "minimized_locations"),
                           ("critsearch", f"Results-CritSearch/{DOT}-CriticalPoints.csv", "critical_points"),
                           ("barrierpointsearch", f"Results-BarrierSearch/{DOT}-BarrierPoints.csv", "barrier_points")):
        state, note = stage(goal)
        copy_out(fs_file(rel), out_dir)
        if state != "ok":
            return done(f"reproduced_{goal}_{state}", note)
        n = count_lines(fs_file(rel), delay_first=rel.endswith(".txt"))
        row[col] = "" if n is None else n

    if os.path.isdir(fs_file("patch")):
        shutil.rmtree(fs_file("patch"))
    state, note = stage("patch")
    copy_out(fs_file("patch"), out_dir)
    real, empty = real_patches()
    row["patch_files"] = len(real)
    if state != "ok":
        return done(f"reproduced_patch_{state}", note)
    if not real:
        return done("reproduced_no_patch", f"{len(empty)} empty .patch files" if empty else "no .patch file written")
    verification, vpass, vruns, note = verify_patch(real, delay, tdir)
    row.update({"patch_verification": verification, "verify_pass": "" if vpass is None else vpass,
                "verify_runs": "" if vruns is None else vruns})
    return done("reproduced_patch_verified" if verification == "verified" else "reproduced_patch_not_verified", note)


def main():
    with open(E["FS_TESTS"], encoding="utf-8") as f:
        tests = [ln.strip() for ln in f if ln.strip()]
    rows = []
    dirty = ""
    for raw in tests:
        if dirty:
            row = {c: "" for c in COLUMNS}
            row.update(GROUP)
            row.update({"test": raw, "status": "not_run_clone_not_clean", "log_dir": test_dir(raw),
                        "note": f"cleanup after an earlier test {dirty}"})
            rows.append(row)
        else:
            try:
                row = run_one(raw)
            except Exception:
                tb = traceback.format_exc()
                print(tb)
                row = {c: "" for c in COLUMNS}
                row.update(GROUP)
                row.update({"test": raw, "status": "runner_error", "log_dir": test_dir(raw),
                            "note": tb.strip().splitlines()[-1][:300]})
            if GROUP["build"] == "install ok":
                try:
                    row["cleanup"] = cleanup_clone(row["log_dir"])
                except Exception:
                    print(traceback.format_exc())
                    row["cleanup"] = "failed: " + traceback.format_exc().strip().splitlines()[-1][:300]
                print(f"{raw}: cleanup {row['cleanup']}")
                if row["cleanup"] != "ok":
                    dirty = row["cleanup"]
            rows.append(row)
        with open(OUT, "w") as f:
            json.dump({**GROUP, "columns": COLUMNS, "tests": rows,
                       "settings": {"baseline_runs": BASELINE_RUNS, "verify_runs": VERIFY_RUNS,
                                    "goal_timeout_s": GOAL_TIMEOUT, "run_timeout_s": RUN_TIMEOUT}},
                      f, indent=2)
    print(f"wrote {OUT}: {len(rows)} of {len(tests)} tests")


if __name__ == "__main__":
    main()
