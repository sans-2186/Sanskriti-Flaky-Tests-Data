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
import json
import os
import sys
from collections import Counter

PR_DATA = os.environ.get("PR_DATA", "pr-data.csv")
DETECT_DIR = os.environ.get("DETECT_DIR", "detect_results")
FS_DIR = os.environ.get("FS_DIR", "fs_results")
OUT = os.environ.get("OUT_DIR", "Sanskriti_Tiwari")
MODULES = os.environ.get("MODULES_CSV", "inputs/modules.csv")
GROUPS = os.environ.get("GROUPS_CSV", "inputs/nod_groups.csv")
DETECT_IDXS = json.loads(os.environ.get("DETECT_IDXS", "[]"))
GROUP_IDXS = json.loads(os.environ.get("GROUP_IDXS", "[]"))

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
]


def canon(t: str) -> str:
    return (t or "").strip().replace("#", ".").split("(")[0].strip()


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


def main():
    known = load_known(PR_DATA)
    modules = load_inputs(MODULES)
    groups = load_inputs(GROUPS)
    os.makedirs(OUT, exist_ok=True)
    cells = os.path.join(OUT, "table_cells")

    idf_rows, nd_rows, per, settings = [], [], [], set()
    for idx in DETECT_IDXS:
        inp = modules[idx]
        doc = load_result(DETECT_DIR, idx)
        if doc is None:
            per.append([inp["project"], inp["sha"], module_label(inp["module"]), "no_result",
                        "", "", "", "", "", "", "", "", ""])
            continue
        settings.add(json.dumps(doc.get("settings", {}), sort_keys=True))
        idf = [canon(t) for t in doc.get("idflakies") or []]
        nd = [canon(t) for t in doc.get("nondex") or []]
        built = doc.get("build") == "install ok"
        idf_rows += [(inp["project"], inp["sha"], t) for t in idf]
        nd_rows += [(inp["project"], inp["sha"], t) for t in nd]
        per.append([
            inp["project"], inp["sha"], module_label(inp["module"]), doc.get("build", ""),
            doc.get("jdk", ""), doc.get("idflakies_run", ""), doc.get("nondex_run", ""),
            len(idf) if built else "", len(nd) if built else "",
            len(set(idf) & set(nd)) if built else "", len(set(idf) | set(nd)) if built else "",
            doc.get("log_dir", ""), "; ".join(doc.get("parse_errors") or []),
        ])

    idf_rows, nd_rows = dedup(idf_rows), dedup(nd_rows)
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
    write_csv(os.path.join(OUT, "Sanskriti_Tiwari_idflakies.csv"), head3, idf_rows)
    write_csv(os.path.join(OUT, "Sanskriti_Tiwari_nondex.csv"), head3, nd_rows)
    write_csv(os.path.join(OUT, "Sanskriti_Tiwari_per_project.csv"),
              ["project_name", "sha", "module", "build", "jdk", "idflakies_run", "nondex_run",
               "idflakies", "nondex", "both", "unique_total", "log_dir", "parse_errors"], per)
    for name, head, rows in (("idflakies", head3, idf_rows), ("nondex", head3, nd_rows),
                             ("both", head4, both_how), ("unique", head4, unique_rows)):
        write_csv(os.path.join(cells, f"Sanskriti_Tiwari_{name}_all.csv"), head, rows)
        write_csv(os.path.join(cells, f"Sanskriti_Tiwari_{name}_new.csv"), head, split_new(rows))

    fs_rows, fs_settings, n_inputs = [], set(), 0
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
            if t is None:
                cls, meth = canon(raw).rsplit(".", 1)
                t = {c: "" for c in FS_COLUMNS}
                t.update({"project": inp["project"], "url": inp["url"], "sha": inp["sha"],
                          "module": inp["module"], "test": f"{cls}#{meth}", "status": "no_result",
                          "note": "no row in the group's result file" if doc else "no result file for the group"})
            t = dict(t)
            t["project"] = inp["project"]
            t["module"] = module_label(inp["module"])
            fs_rows.append([t.get(c, "") for c in FS_COLUMNS])
    if len(fs_rows) != n_inputs:
        sys.exit(f"flakesync rows {len(fs_rows)} != selected input tests {n_inputs}")
    write_csv(os.path.join(OUT, "Sanskriti_Tiwari_flakesync.csv"), FS_COLUMNS, fs_rows)

    def count_new(rows):
        return sum(1 for r in rows if is_new(r[2]))

    write_csv(os.path.join(OUT, "Sanskriti_Tiwari_summary.csv"),
              ["metric", "flaky_tests", "new_not_in_idoft"],
              [["iDFlakies", len(idf_rows), count_new(idf_rows)],
               ["NonDex", len(nd_rows), count_new(nd_rows)],
               ["Detected by both", len(both_rows), count_new(both_rows)],
               ["Unique across both", len(unique_rows), count_new(unique_rows)]])

    status_i = FS_COLUMNS.index("status")
    outcomes = Counter(r[status_i] for r in fs_rows)
    builds = Counter(r[3] for r in per)
    lines = [
        "# RIDE flaky-test detection — Sanskriti_Tiwari",
        "",
        f"Modules selected for iDFlakies + NonDex: {len(DETECT_IDXS)}. Build results: "
        + ", ".join(f"{k}: {v}" for k, v in sorted(builds.items())) + ".",
        "Detection settings recorded in the results: " + "; ".join(sorted(settings)) + ".",
        "",
        "| | Flaky tests | New (not in IDoFT) |",
        "|---|---:|---:|",
        f"| iDFlakies | {len(idf_rows)} | {count_new(idf_rows)} |",
        f"| NonDex | {len(nd_rows)} | {count_new(nd_rows)} |",
        f"| Detected by both | {len(both_rows)} | {count_new(both_rows)} |",
        f"| Unique across both | {len(unique_rows)} | {count_new(unique_rows)} |",
        "",
        "## FlakeSync",
        "",
        f"Input: {n_inputs} IDoFT NOD tests in {len(GROUP_IDXS)} module groups.",
        "FlakeSync settings recorded in the results: " + "; ".join(sorted(fs_settings)) + ".",
        "",
        "| Status | Tests |",
        "|---|---:|",
    ]
    lines += [f"| {k} | {v} |" for k, v in sorted(outcomes.items(), key=lambda kv: (-kv[1], kv[0]))]
    lines += [f"| **total** | **{sum(outcomes.values())}** |", ""]
    with open(os.path.join(OUT, "Sanskriti_Tiwari_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("wrote", OUT, "modules", len(per), "idf", len(idf_rows), "nd", len(nd_rows),
          "fs rows", len(fs_rows), dict(outcomes))


if __name__ == "__main__":
    main()
