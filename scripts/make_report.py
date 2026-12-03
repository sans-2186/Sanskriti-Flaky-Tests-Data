#!/usr/bin/env python3
"""Build Sanskriti_Tiwari/REPORT.html (printed to REPORT.pdf) from the result files.

Every number in the report is computed here from:
  Sanskriti_Tiwari/*.csv, overlap_counts.json, excluded_overlap.csv
  inputs/modules.csv, inputs/nod_groups.csv, inputs/nod_tests.csv
  IDoFT pr-data.csv (PR_DATA)
  RUN_INFO: JSON with the Actions runs (ids, times, job counts, runner image, JDKs)
  LOGS_DIR (optional): the extracted logs, used only for the build-failure reasons

Usage: PR_DATA=pr-data.csv RUN_INFO=inputs/report_run_info.json [LOGS_DIR=logs] python3 scripts/make_report.py
       google-chrome --headless=old --no-sandbox --no-pdf-header-footer \
           --print-to-pdf=Sanskriti_Tiwari/REPORT.pdf file://$PWD/Sanskriti_Tiwari/REPORT.html
(Chrome may stay open after it reports "bytes written"; stop it then.)
"""
import collections
import csv
import datetime
import html
import io
import json
import os
import re
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_failures import canon  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES = os.environ.get("RESULTS_DIR", os.path.join(ROOT, "Sanskriti_Tiwari"))
PR_DATA = os.environ["PR_DATA"]
RUN_INFO = json.load(open(os.environ["RUN_INFO"]))
LOGS_DIR = os.environ.get("LOGS_DIR", "")
OUT = os.environ.get("OUT_HTML", os.path.join(RES, "REPORT.html"))


def rows(name, folder=RES):
    with open(os.path.join(folder, name), encoding="utf-8") as f:
        return list(csv.DictReader(f))


def nu(u):
    u = (u or "").strip().lower().rstrip("/")
    return u[:-4] if u.endswith(".git") else u


def esc(x):
    return html.escape(str(x))


def n(x):
    return f"{x:,}"


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "–"


# ------------------------------------------------------------------ data
modules = rows("modules.csv", os.path.join(ROOT, "inputs"))
groups = rows("nod_groups.csv", os.path.join(ROOT, "inputs"))
nod_tests = rows("nod_tests.csv", os.path.join(ROOT, "inputs"))
per = rows("Sanskriti_Tiwari_per_project.csv")
validity = rows("Sanskriti_Tiwari_failure_validity.csv")
flaky = rows("Sanskriti_Tiwari_flaky_tests.csv")
fs = rows("Sanskriti_Tiwari_flakesync.csv")
excluded = rows("excluded_overlap.csv")
summary = {r["metric"]: r for r in rows("Sanskriti_Tiwari_summary.csv")}
counts = json.load(open(os.path.join(RES, "overlap_counts.json")))
pr_data = list(csv.DictReader(open(PR_DATA, encoding="utf-8")))

assert len(per) == len(modules), "per_project rows must follow inputs/modules.csv"
for m, p in zip(modules, per):
    assert (m["project"], m["sha"]) == (p["project_name"], p["sha"]), (m, p)
url_of = {m["project"]: nu(m["url"]) for m in modules}

builds = collections.Counter(p["build"] for p in per)
built = [p for p in per if p["build"] == "install ok"]
jdk = collections.Counter(p["jdk"] for p in built)
n_ps = len({(m["project"], m["sha"]) for m in modules})
n_repos = len({nu(m["url"]) for m in modules})


def rc(s):
    m = re.search(r"rc=(\S+)", s or "")
    return m.group(1) if m else "not run"


idf_rc = collections.Counter(rc(p["idflakies_run"]) for p in built)
nd_rc = collections.Counter(rc(p["nondex_run"]) for p in built)

vcount = collections.Counter((r["tool"], r["validity"]) for r in validity)
rule_count = collections.Counter((r["tool"], r["validity"], r["rule"]) for r in validity if r["validity"] != "valid")
no_log_rows = sum(1 for r in flaky if "logs not uploaded" in r["Notes"])

uniq = {}
for tool in ("iDFlakies", "NonDex", "FlakeSync"):
    uniq[tool] = {(url_of.get(r["project_name"]), r["sha"], canon(r["test"]))
                  for r in validity if r["tool"] == tool and r["validity"] == "valid"}
both = uniq["iDFlakies"] & uniq["NonDex"]
all3 = uniq["iDFlakies"] & uniq["NonDex"] & uniq["FlakeSync"]
union = uniq["iDFlakies"] | uniq["NonDex"]
idoft_names = {canon(r["Fully-Qualified Test Name (packageName.ClassName.methodName)"]) for r in pr_data}
idoft_ps = {(nu(r["Project URL"]), r["SHA Detected"].strip(), canon(r["Fully-Qualified Test Name (packageName.ClassName.methodName)"]))
            for r in pr_data}
new_name = {t for t in union if t[2] not in idoft_names}
new_ps = {t for t in union if t not in idoft_ps}
cat = collections.Counter(r["Category"] for r in flaky)
in_pr = collections.Counter((r["Tool"], r["In pr-data (yes/no)"]) for r in flaky)

# consistency checks against the merge output
assert len(uniq["iDFlakies"]) == int(summary["iDFlakies"]["flaky_tests"])
assert len(uniq["NonDex"]) == int(summary["NonDex"]["flaky_tests"])
assert len(union) == counts["X_idflakies_or_nondex"]
assert len(both) == int(summary["Detected by both"]["flaky_tests"])
assert len(all3) == int(summary["Detected by all three"]["flaky_tests"])
both_fs_rows = list(csv.DictReader(open(os.path.join(RES, "flakesync_on_both.csv"), encoding="utf-8")))
assert len(both_fs_rows) == len(both)
assert all(r["baseline_pass"] == "10" and r["baseline_fail"] == "0" for r in both_fs_rows)
bfs = collections.Counter(r["status"] for r in both_fs_rows)
assert sum(bfs.values()) == len(both) and set(bfs) <= {"not_reproduced", "no_concurrent_methods", "reproduced"}
both_fs = (f"{n(bfs['not_reproduced'])} passed all 10 runs with no delay and did not fail under injected delay. "
           f"{n(bfs['no_concurrent_methods'])} had no concurrent methods")
assert len(new_name) == int(summary["Unique across both"]["new_not_in_idoft"])
assert len(new_ps) == counts["X_not_in_idoft"]
assert counts["N_total"] == counts["N_total_idoft_tests"] + counts["X_not_in_idoft"]
assert counts["Z"] == counts["N_total"] - counts["X_idflakies_or_nondex"] - counts["Y_flakesync_input"]
assert len(fs) == len(nod_tests)

# re-detection of IDoFT tests in modules that built
mod_key = {(nu(m["url"]), m["sha"].strip(), (m["module"] or ".").strip()): p for m, p in zip(modules, per)}
cand = collections.defaultdict(set)
for r in validity:
    cand[r["tool"]].add((url_of.get(r["project_name"]), r["sha"], canon(r["test"])))
redetect = collections.Counter()
redetect_by_timeout = collections.Counter()
for r in pr_data:
    k3 = (nu(r["Project URL"]), r["SHA Detected"].strip(), (r["Module Path"] or ".").strip())
    p = mod_key.get(k3)
    if p is None:
        continue
    cats = set(re.split(r"[;,]\s*", r["Category"]))
    t = (k3[0], k3[1], canon(r["Fully-Qualified Test Name (packageName.ClassName.methodName)"]))
    for kind, tool, run_field, hit in (("ID", "NonDex", "nondex_run", "ID" in cats),
                                       ("OD", "iDFlakies", "idflakies_run", bool(cats & {"OD", "OD-Vic", "OD-Brit"}))):
        if not hit:
            continue
        if p["build"] != "install ok":
            redetect[(kind, "module not built")] += 1
            continue
        res = "counted" if t in uniq[tool] else ("reported, rejected by rules" if t in cand[tool] else "not reported")
        redetect[(kind, res)] += 1
        redetect_by_timeout[(kind, rc(p[run_field]) == "124", res == "counted")] += 1

# build-failure reasons
REASONS = [
    ("parent POM, dependency or plugin can no longer be downloaded",
     r"Non-resolvable|could not be resolved|Could not resolve|Could not collect|Could not find artifact|"
     r"Could not transfer|problems were encountered while processing the POMs|PluginResolutionException"),
    ("compilation error", r"COMPILATION ERROR|maven-compiler-plugin|Compilation failure"),
    ("module path not found in the project", r"Could not find the selected project|specified with the -f/--file"),
    ("mvn install exceeded its time cap", r"timeout after"),
    ("tests failed during install", r"Tests run:.*FAILURE"),
    ("another Maven plugin failed (code generation, checks, packaging)", r"Failed to execute goal|PluginManagerException|MavenExecutionException"),
]
build_reasons = collections.Counter()
if LOGS_DIR:
    for p in per:
        if p["build"] != "install failed":
            continue
        d = os.path.join(LOGS_DIR, os.path.basename(p["log_dir"] or ""))
        att = os.path.join(d, "jdk-attempts.log")
        text = ""
        if os.path.isfile(att):
            last = open(att, errors="replace").read().strip().splitlines()[-1:]
            text = last[0] if last else ""
            m = re.search(r"log=(\S+)", text)
            if m and os.path.isfile(os.path.join(d, m.group(1))):
                text += "\n" + open(os.path.join(d, m.group(1)), errors="replace").read()[-20000:]
        if not text:
            build_reasons["logs not uploaded"] += 1
            continue
        build_reasons[next((name for name, pat in REASONS if re.search(pat, text)), "other")] += 1
    assert sum(build_reasons.values()) == builds["install failed"]

fs_status = collections.Counter(r["status"] for r in fs)
assert sum(fs_status.values()) == len(nod_tests)
repro = [r for r in fs if r["status"].startswith("reproduced")]
fs_valid = [r for r in repro if r["failure_validity"] == "valid"]
top_projects = collections.Counter(r["Project URL"].split("github.com/")[-1] for r in flaky
                                   if r["Tool"] in ("iDFlakies", "NonDex")).most_common(12)


# ------------------------------------------------------------------ charts
def svg(fig):
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight")
    plt.close(fig)
    s = buf.getvalue()
    return s[s.index("<svg"):]


plt.rcParams.update({"font.size": 9, "font.family": "DejaVu Sans"})


def hbar(labels, values, title, color="#2f5d8a", width=6.2):
    fig, ax = plt.subplots(figsize=(width, 0.32 * len(labels) + 0.6))
    ax.barh(range(len(labels)), values, color=color)
    ax.set_yticks(range(len(labels)), labels)
    ax.invert_yaxis()
    for i, v in enumerate(values):
        ax.text(v, i, f" {v:,}", va="center", fontsize=8)
    ax.set_title(title, fontsize=10, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.set_xlim(0, max(values) * 1.15)
    return svg(fig)


chart_build = hbar([k for k, _ in builds.most_common()], [v for _, v in builds.most_common()],
                   f"Build outcome of the {n(len(per))} modules")
chart_reasons = hbar([k for k, _ in build_reasons.most_common()], [v for _, v in build_reasons.most_common()],
                     f"Why {n(builds['install failed'])} modules did not build (last JDK attempt)", "#8a4b2f") if build_reasons else ""
chart_top = hbar([k for k, _ in top_projects], [v for _, v in top_projects],
                 "Projects with the most counted iDFlakies/NonDex rows", "#3d7a4f")
chart_fs = hbar([k for k, _ in fs_status.most_common()], [v for _, v in fs_status.most_common()],
                f"FlakeSync status of the {len(nod_tests)} NOD input tests", "#6a4c93")


# ------------------------------------------------------------------ html helpers
def table(head, body, cls=""):
    out = [f'<table class="{cls}"><thead><tr>' + "".join(f"<th>{esc(h)}</th>" for h in head) + "</tr></thead><tbody>"]
    for r in body:
        out.append("<tr>" + "".join(f"<td>{c if isinstance(c, Markup) else esc(c)}</td>" for c in r) + "</tr>")
    out.append("</tbody></table>")
    return "".join(out)


class Markup(str):
    pass


def code(s):
    return Markup(f"<code>{esc(s)}</code>")


runs = RUN_INFO["runs"]
gen = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=-6))).strftime("%b %d, %Y %I:%M %p CST")
commit = RUN_INFO.get("repo_commit", "")

H = []
H.append(f"""<section class="title">
<h1>Flaky Tests in IDoFT Projects: Detection with iDFlakies, NonDex and FlakeSync</h1>
<p class="sub">Sanskriti Tiwari (sut230001@utdallas.edu) · RIDE</p>
<p class="meta">Repository <code>sans-2186/Sanskriti-Flaky-Tests-Data</code>, branch <code>fix/flakesync-valid</code>{', commit <code>' + esc(commit) + '</code>' if commit else ''}.<br>
Data: GitHub Actions {'runs' if len(runs) > 1 else 'run'} {', '.join(esc(r['id']) for r in runs)}. Report generated {gen} by <code>scripts/make_report.py</code>; every number below is computed by that script from the files in <code>Sanskriti_Tiwari/</code>.</p>
</section>""")

H.append("<h2>1. Summary</h2>")
H.append(table(["Measure", "Value"], [
    ["IDoFT project+SHAs / repositories / Maven modules selected", f"{n(n_ps)} / {n(n_repos)} / {n(len(modules))}"],
    ["Modules that built and were tested", f"{n(builds['install ok'])} ({pct(builds['install ok'], len(modules))})"],
    ["Flaky tests found by iDFlakies (unique project+SHA+test)", n(len(uniq['iDFlakies']))],
    ["Flaky tests found by NonDex (unique)", n(len(uniq['NonDex']))],
    ["Found by both", f"{n(len(both))} ({pct(len(both), len(union))} of the union)"],
    ["Found by all three", n(len(all3))],
    ["X = found by iDFlakies or NonDex", n(len(union))],
    ["\u00a0\u00a0\u00a0\u00a0of which the test name is nowhere in IDoFT pr-data.csv", n(len(new_name))],
    ["FlakeSync input tests (IDoFT NOD) / sent to FlakeSync after overlap removal (Y)",
     f"{len(nod_tests)} / {counts['Y_flakesync_input']}"],
    ["FlakeSync: reproduced with a delay / counted after the failure rules", f"{len(repro)} / {len(fs_valid)}"],
    ["N_total / Z = N_total − (X + Y)", f"{n(counts['N_total'])} / {n(counts['Z'])}"],
]))
H.append(f"""<p>A test is counted only if its failure is a <b>test failure after a successful build</b> (section 4).
"Row" means one test in one module; "unique" counts a project+SHA+test once even if two modules or both tools report it.
The CSV handed in, <code>Sanskriti_Tiwari_flaky_tests.csv</code>, has one row per counted test per tool and module
({n(len(flaky))} rows). Found by all three means the same repository, SHA and test was counted for iDFlakies, NonDex
and FlakeSync. It is {n(len(all3))}. FlakeSync was then run on the {n(len(both))} tests both detectors counted
(10 runs with no delay, then delay injection). {both_fs}.</p>""")

H.append("<h2>2. Definitions</h2>")
H.append(table(["Term", "Meaning in this report"], [
    ["OD (order-dependent)", "fails or passes depending on the order of the tests; searched with iDFlakies"],
    ["ID (implementation-dependent)", "fails when Java APIs with unspecified order (HashMap iteration, reflection order, ...) "
                                      "return a different order; searched with NonDex"],
    ["NOD / async", "fails depending on thread timing; FlakeSync injects delays to reproduce it"],
    ["N_total", f"the {n(counts['N_total_idoft_tests'])} IDoFT tests listed for the project+SHAs of this run, plus the "
                f"{n(counts['X_not_in_idoft'])} flaky tests we found that IDoFT does not list for that project+SHA"],
    ["X", "unique tests counted for iDFlakies or NonDex"],
    ["Y", "FlakeSync input after removing tests in X (the tools are used disjointly)"],
    ["Z", "N_total − (X + Y): tests of these projects that no tool found flaky and that FlakeSync did not get"],
    ["New", "the fully-qualified test name does not appear anywhere in IDoFT pr-data.csv"],
]))

H.append("<h2>3. Inputs and method</h2>")
H.append(f"""<p><b>IDoFT data.</b> <code>pr-data.csv</code> from TestingResearchIllinois/idoft, {n(len(pr_data))} rows,
last changed in IDoFT commit <code>{esc(RUN_INFO['idoft_commit'])}</code> ({esc(RUN_INFO['idoft_date'])}); the copy used is byte-identical to it.</p>
<p><b>Detection input</b> (<code>inputs/modules.csv</code>, <code>scripts/select_ride_inputs.py</code>): for each of the
{n(n_ps)} project+SHAs in IDoFT, the module with the most IDoFT ID/OD tests, plus every module that has IDoFT NOD tests:
{n(len(modules))} modules in {n(n_repos)} repositories. Each module is cloned at the IDoFT SHA and built alone
(<code>mvn install -pl &lt;module&gt; -am</code>, tests skipped), trying JDK 8, then 11, then 17.</p>
<p><b>FlakeSync input</b> (<code>inputs/nod_tests.csv</code>): the {len(nod_tests)} IDoFT tests of category NOD in those
modules ({len(groups)} modules of {len({g['project'] for g in groups})} projects).</p>""")
H.append(table(["Setting", "Value"], [
    ["Runner", f"GitHub-hosted, image {RUN_INFO['runner_image']}"],
    ["JDKs (Temurin)", RUN_INFO["jdks"]],
    ["Maven", RUN_INFO["maven"]],
    ["iDFlakies", "idflakies-maven-plugin 2.0.0, detector random-class-method, 5 rounds, 600 s cap per module"],
    ["NonDex", "nondex-maven-plugin 2.2.1, 3 shuffled runs after one clean run, 480 s cap per module"],
    ["FlakeSync", "commit 54ebfa3 (built with JDK 8); per test: 10 runs without delay, then concurrent-method search, "
                  "delay-location search, delta debugging, critical-point and barrier-point search, patch and "
                  "patch verification (10/10 passes needed); 480 s cap per goal"],
    ["Overlap", "tests counted by iDFlakies or NonDex in the same project+SHA are removed from the FlakeSync input "
                f"({counts['nod_tests_excluded_overlap']} of {counts['nod_tests_selected']} NOD tests)"],
    ["Jobs", "; ".join(f"run {esc(r['id'])}: {esc(r['what'])}, {esc(r['start'])} – {esc(r['end'])}, "
                      f"{esc(r['jobs'])}" for r in runs)],
]))
H.append("""<p>Workflow: <code>.github/workflows/ride_flow.yml</code> (prep → detect → overlap → flakesync → merge).
Scripts: <code>run_module.sh</code> (build + tools), <code>lib_build.sh</code> (JDK fallback),
<code>run_flakesync_nod.sh</code> and <code>flakesync_tests.py</code> (FlakeSync), <code>exclude_overlap.py</code>,
<code>parse_failures.py</code> (failure rules), <code>merge_ride_outputs.py</code> (CSVs and counts).</p>""")

H.append("<h2>4. What counts as a failure</h2>")
H.append("""<p>All decisions are made in one script, <code>scripts/parse_failures.py</code>; its header lists each rule
and the function applying it, and <code>FAILURE_PARSING_REPORT.md</code> explains them with accepted and rejected log
excerpts. A candidate is any test a tool reported. Each candidate keeps a row in
<code>Sanskriti_Tiwari_failure_validity.csv</code> with its validity, matched rule and evidence lines; only
<code>valid</code> rows are counted.</p>""")
H.append(table(["Rule", "Function", "Requirement"], [
    ["B1", code("build_ok()"), "the module's mvn install ended in BUILD SUCCESS"],
    ["I1", code("idf_started()"), "iDFlakies printed ROUNDS_CALCULATED (it compiled and ran the tests)"],
    ["I2", code("idf_verified()"), "iDFlakies re-ran the failing order: 'Verified <test>, status: expected FAILURE/ERROR, got FAILURE/ERROR'"],
    ["I3", code("idf_revealed()"), "the saved result files show the test failing in one order and passing in the other"],
    ["I4", code("idf_exception()"), "the exception is not an infrastructure error (X1)"],
    ["N1", code("nd_started()"), "NonDex started a surefire run (nondexExecid= line)"],
    ["N2", code("nd_clean_failure()"), "the test does not fail in NonDex's clean (unshuffled) run"],
    ["N3", code("nd_shuffled_failure()"), "surefire reports the test failed in a shuffled run (console line, summary or TEST-*.xml)"],
    ["N4", code("nd_exception()"), "that exception is not an infrastructure error (X1)"],
    ["F1–F4", code("classify_flakesync()"), "BUILD SUCCESS; 10/10 passes without delay; surefire failure in a delayed run; not an infrastructure error"],
    ["X1", code("infra_reason()"), "infrastructure errors: missing classes/methods, unresolved compilation, crashed fork, timeouts, OutOfMemoryError"],
]))

H.append("<h2>5. Build results</h2>")
H.append(f"""<p>{n(builds['install ok'])} of {n(len(per))} modules built
(JDK 8: {n(jdk.get('8', 0))}, JDK 11: {n(jdk.get('11', 0))}, JDK 17: {n(jdk.get('17', 0))}).
Modules that did not build are not tested by any tool and contribute no flaky tests.</p>""")
H.append(f'<div class="fig">{chart_build}</div>')
if chart_reasons:
    H.append(f'<div class="fig">{chart_reasons}</div>')
    H.append("<p class='note'>Reasons are matched in this order against the last JDK attempt's reason and install log: "
             + "; ".join(esc(n_) for n_, _ in REASONS) + ".</p>")
H.append(table(["Tool exit in built modules", "iDFlakies", "NonDex"], [
    ["0 (finished, no failing test)", n(idf_rc.get("0", 0)), n(nd_rc.get("0", 0))],
    ["1 (failing test found, or tool error)", n(idf_rc.get("1", 0)), n(nd_rc.get("1", 0))],
    ["124 (stopped at the time cap)", n(idf_rc.get("124", 0)), n(nd_rc.get("124", 0))],
] + ([["no exit code recorded (logs missing)", n(idf_rc.get("not run", 0)), n(nd_rc.get("not run", 0))]]
     if idf_rc.get("not run") or nd_rc.get("not run") else [])))
H.append("<p class='note'>A tool stopped at its cap may still have printed failures before it stopped; those are "
         "checked by the same rules and noted in the evidence file.</p>")

H.append("<h2>6. Detection results</h2>")
H.append(table(["Tool", "Candidates", "Counted (valid)", "Fails in clean run", "Not a test failure", "Build failure"], [
    [t, n(sum(v for (tt, _), v in vcount.items() if tt == t)), n(vcount[(t, "valid")]),
     n(vcount[(t, "fails_in_clean_run")]), n(vcount[(t, "not_a_test_failure")]), n(vcount[(t, "build_failure")])]
    for t in ("iDFlakies", "NonDex", "FlakeSync")]))
H.append("<p class='note'>Rows per module; FlakeSync candidates are its reproduced tests. Most common rejection rules: "
         + "; ".join(f"{esc(t)} {esc(r)}: {n(c)}" for (t, _, r), c in rule_count.most_common(5)) + ".</p>")
H.append(table(["", "iDFlakies", "NonDex", "Union"], [
    ["Unique flaky tests", n(len(uniq["iDFlakies"])), n(len(uniq["NonDex"])), n(len(union))],
    ["\u00a0\u00a0\u00a0\u00a0test name nowhere in IDoFT", n(len([t for t in uniq["iDFlakies"] if t[2] not in idoft_names])),
     n(len([t for t in uniq["NonDex"] if t[2] not in idoft_names])), n(len(new_name))],
    ["\u00a0\u00a0\u00a0\u00a0not listed by IDoFT for that project+SHA", n(len(uniq["iDFlakies"] - idoft_ps)), n(len(uniq["NonDex"] - idoft_ps)),
     n(len(new_ps))],
    ["Found by both tools", "", "", f"{n(len(both))} ({pct(len(both), len(union))})"],
]))
H.append(f"<p>Categories of the counted rows: " + ", ".join(f"{esc(k)} {n(v)}" for k, v in cat.most_common())
         + ". OD-Vic: the test failed in the order iDFlakies found and passed in its intended order; OD-Brit: the "
           "reverse. The logs of some modules were not uploaded (section 9); their "
           f"{no_log_rows} rows have an empty Flaky Result, and their iDFlakies rows the category 'OD' without a side.</p>")
H.append(f'<div class="fig">{chart_top}</div>')

H.append("<h3>Re-detection of IDoFT's known flaky tests</h3>")
H.append("<p>IDoFT tests in the selected modules, by whether our run counted them again (same repository, SHA and test).</p>")
H.append(table(["IDoFT tests in selected modules", "ID (NonDex)", "OD (iDFlakies)"], [
    [k, n(redetect[("ID", k)]), n(redetect[("OD", k)])]
    for k in ("counted", "reported, rejected by rules", "not reported", "module not built")]
    + [["re-detection rate in built modules",
        pct(redetect[("ID", "counted")], sum(v for (k, r), v in redetect.items() if k == "ID" and r != "module not built")),
        pct(redetect[("OD", "counted")], sum(v for (k, r), v in redetect.items() if k == "OD" and r != "module not built"))]]))
rate = {}
for kind in ("ID", "OD"):
    for to in (False, True):
        hit = redetect_by_timeout[(kind, to, True)]
        tot = hit + redetect_by_timeout[(kind, to, False)]
        rate[(kind, to)] = f"{pct(hit, tot)} ({n(hit)}/{n(tot)})"
H.append(table(["Re-detection rate", "ID (NonDex)", "OD (iDFlakies)"], [
    ["tool finished within its cap", rate[("ID", False)], rate[("OD", False)]],
    ["tool stopped at its cap", rate[("ID", True)], rate[("OD", True)]],
]))
capped_idf = [p for p in built if rc(p["idflakies_run"]) == "124"]
H.append(f"<p class='note'>In the {n(len(capped_idf))} modules where iDFlakies stopped at its cap it still counted "
         f"{n(sum(int(p['idflakies'] or 0) for p in capped_idf))} test rows, none of them an IDoFT OD test of that module. "
         "A low rate does not mean IDoFT is wrong: flaky tests fail only sometimes, and our budgets "
         "(5 iDFlakies rounds, 3 NonDex runs) are small. Tests IDoFT lists at a module path other than the one "
         "selected are not in this table.</p>")

H.append("<div class='keep'><h2>7. FlakeSync results</h2>")
H.append(f"""<p>{len(nod_tests)} IDoFT NOD tests in {len(groups)} modules; {counts['nod_tests_excluded_overlap']}
were removed because iDFlakies or NonDex counted them (<code>excluded_overlap.csv</code>). Every input test has
exactly one status.</p>""")
H.append(f'<div class="fig">{chart_fs}</div></div>')
H.append(table(["Project", "Test", "Delay (ms)", "Delay locations", "Status", "Exception in the delayed run",
               "Validity (rules)"], [
    [r["project"], r["test"].split(".")[-1].replace("#", "#\u200b"), re.sub(r"\D", "", r.get("failing_delay", "")) or "",
     r["delay_locations"], r["status"].replace("_", "_\u200b"),
     re.split(r"[:\s]", r.get("delayed_failure", "").strip())[0].split(".")[-1],
     f"{r['failure_validity']} ({r['failure_rule']})"]
    for r in repro], "small"))
patched = [r for r in repro if (r.get("patch_files") or "0") not in ("", "0")]
fs_timeout = [r for r in repro if r["failure_validity"] == "not_a_test_failure"
              and re.search(r"Time(d)?out|timed out", r.get("delayed_failure", ""))]
H.append(f"<p class='note'>Reproduced tests with a patch file: {len(patched)}"
         + (", so no patch was verified" if not patched else "") + f". {len(fs_timeout)} of the {len(repro)} "
         "reproductions failed only with a timeout exception and are not counted (rule F4, see section 10).</p>")

H.append("<div class='keep'><h2>8. Evidence examples</h2>")
H.append("<p>Each counted test has an evidence file in <code>valid_failure_logs.zip</code> with the BUILD SUCCESS "
         "line, the failure lines (file:line) and a log excerpt; all raw logs are in <code>logs.tar.xz</code>. "
         "Three examples:</p>")
ex = []
for tool in ("iDFlakies", "NonDex", "FlakeSync"):
    r = next((v for v in validity if v["tool"] == tool and v["validity"] == "valid" and v["evidence_file"]), None)
    if r:
        ex.append([tool, f"{r['project_name']} {r['test'].split('.')[-2]}.{r['test'].split('.')[-1]}",
                   Markup("<br>".join(esc(e[:160]) for e in r["evidence"].split(" || ")[:4]))])
H.append(table(["Tool", "Test", "Evidence lines"], ex, "small") + "</div>")

H.append("<h2>9. Problems during the runs and how they were handled</h2>")
H.append("<ul>" + "".join(f"<li>{esc(p)}</li>" for p in RUN_INFO["problems"]) + "</ul>")

H.append("<h2>10. Limitations</h2>")
H.append(f"""<ul>
<li>{n(len(per) - builds['install ok'])} of {n(len(per))} modules ({pct(len(per) - builds['install ok'], len(per))}) were not tested because the build, the checkout or the
job failed (section 5); the most common reason is a parent POM, dependency or plugin that can no longer be downloaded.</li>
<li>Rule X1 treats timeouts as infrastructure errors, also in FlakeSync, where the injected delay itself can cause the
timeout. With timeouts accepted, FlakeSync would count {len(fs_valid) + len(fs_timeout)} reproduced tests instead of {len(fs_valid)}
(section 7).</li>
<li>Small budgets: iDFlakies 5 rounds (stopped at the cap in {n(idf_rc.get('124', 0))} built modules), NonDex 3 runs
(stopped at the cap in {n(nd_rc.get('124', 0))}), FlakeSync 480 s per goal. Rarely failing tests are missed; the counts are
lower bounds.</li>
<li>Each run is one attempt per module on shared GitHub runners; results can vary between runs.</li>
<li>Only one module per project+SHA is tested for ID/OD (plus NOD modules); flaky tests in other modules are not searched.</li>
<li>The Maven version was not logged by the workflow; it is the one installed on the runner image.</li>
<li>Three different "not in IDoFT" measures exist (by test name anywhere; by project+SHA+test; by repository+test in the
CSV column "In pr-data"); each table states which one it uses.</li>
</ul>""")

H.append("<h2>11. Files and reproduction</h2>")
H.append(table(["File (Sanskriti_Tiwari/)", "Content"], [
    [code("Sanskriti_Tiwari_flaky_tests.csv"), "counted flaky tests, IDoFT layout + Tool, Flaky Result, In pr-data"],
    [code("Sanskriti_Tiwari_failure_validity.csv"), "every candidate with validity, rule, reason, evidence"],
    [code("Sanskriti_Tiwari_flakesync.csv"), "one row per NOD input test with every FlakeSync stage"],
    [code("Sanskriti_Tiwari_per_project.csv"), "one row per module: build, JDK, tool exits, counts"],
    [code("excluded_overlap.csv, overlap_counts.json"), "FlakeSync overlap removal; N_total, X, Y, Z"],
    [code("FAILURE_PARSING_REPORT.md"), "the failure rules with accepted and rejected examples"],
    [code("valid_failure_logs.zip, logs.tar.xz"), "evidence per counted test; all raw logs"],
    [code("code/"), "copies of parse_failures.py, merge_ride_outputs.py, exclude_overlap.py"],
]))
H.append("<p>To regenerate: trigger the workflow by editing <code>.github/ride_flow_run.json</code>, or re-run "
         "<code>parse_failures.py</code> / <code>merge_ride_outputs.py</code> on a run's artifacts, then "
         "<code>scripts/make_report.py</code>.</p>")

CSS = """
@page { size: Letter; margin: 0.6in 0.55in 0.6in 0.55in; @bottom-right { content: counter(page); } }
body { font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 9.6pt; color: #1b1b1b; line-height: 1.38; }
h1 { font-size: 19pt; color: #1f3a68; margin: 0 0 6px; }
h2, h3 { break-after: avoid; page-break-after: avoid; } .keep { break-inside: avoid; page-break-inside: avoid; }
h2 { font-size: 13pt; color: #1f3a68; border-bottom: 1px solid #c9d3e3; padding-bottom: 2px; margin: 18px 0 6px; page-break-after: avoid; }
h3 { font-size: 11pt; color: #1f3a68; margin: 12px 0 4px; }
.title { border-bottom: 3px solid #1f3a68; padding-bottom: 8px; margin-bottom: 8px; }
.sub { font-size: 11pt; margin: 2px 0; } .meta { font-size: 8.6pt; color: #444; }
table { border-collapse: collapse; width: 100%; margin: 6px 0 8px; page-break-inside: avoid; }
th, td { overflow-wrap: break-word; border: 1px solid #c9d3e3; padding: 3px 6px; text-align: left; vertical-align: top; }
th { background: #e8eef7; } td:not(:first-child) { }
table.small td, table.small th { font-size: 8pt; }
code { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.4pt; background: #f2f4f8; padding: 0 2px; }
.note { font-size: 8.4pt; color: #444; } .fig { margin: 4px 0; page-break-inside: avoid; } .fig svg { max-width: 100%; height: auto; }
ul { margin: 4px 0 8px 18px; padding: 0; } li { margin: 2px 0; }
"""
with open(OUT, "w", encoding="utf-8") as f:
    f.write(f"<!doctype html><html><head><meta charset='utf-8'><title>Flaky test report — Sanskriti Tiwari</title>"
            f"<style>{CSS}</style></head><body>{''.join(H)}</body></html>")
print("wrote", OUT)
