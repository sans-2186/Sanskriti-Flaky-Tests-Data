#!/usr/bin/env python3
"""Remove from the FlakeSync input every NOD test that iDFlakies or NonDex found
flaky (validity "valid", see parse_failures.py) in this run.

  exclude_overlap.py DETECT_DIR GROUPS_CSV GROUP_IDXS_JSON OUT_DIR

A NOD test overlaps when a valid iDFlakies/NonDex row has the same repository
URL, the same SHA and the same test name (module is not compared: the same
test name at the same SHA is the same test).

Writes to OUT_DIR:
  flakesync_groups.csv  the selected groups with overlapping tests removed;
                        groups left with no test are dropped
  excluded_overlap.csv  one row per removed test and the tool(s) that found it
  overlap_counts.json   N_total, X, Y, Z and what each is made of
Prints group_idxs= and n_groups= for $GITHUB_OUTPUT.
Groups whose own module has no detection result (its detect job failed) are
listed in groups_without_detection_result: their overlap is not checked.

Counts (unique project+SHA+test), as the TA defined them:
  N_total  all tests of the projects in this run: every IDoFT pr-data.csv test
           whose project+SHA was run (detection or FlakeSync), plus tests the
           tools found that IDoFT does not list
  X        tests iDFlakies or NonDex found flaky (valid rows only)
  Y        tests sent to FlakeSync (selected NOD tests minus the overlap)
  Z        N_total - (X + Y)
PR_DATA (environment) is the path of IDoFT pr-data.csv.
"""

import csv
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from parse_failures import canon  # noqa: E402


def key(url, sha, test):
    return (url.strip().lower().rstrip("/").removesuffix(".git"), sha.strip(), canon(test))


def main():
    detect_dir, groups_csv, group_idxs, out_dir = sys.argv[1:5]
    wanted = set(json.loads(group_idxs))
    os.makedirs(out_dir, exist_ok=True)

    found, named, detect_projects, detect_modules = {}, set(), set(), set()
    for name in sorted(os.listdir(detect_dir)) if os.path.isdir(detect_dir) else []:
        if not name.endswith(".json"):
            continue
        doc = json.load(open(os.path.join(detect_dir, name), encoding="utf-8"))
        detect_projects.add(key(doc["url"], doc["sha"], "x.y")[:2])
        detect_modules.add(key(doc["url"], doc["sha"], "x.y")[:2] + ((doc.get("module") or "").strip("/"),))
        for row in doc["candidates"]:
            k = key(doc["url"], doc["sha"], row["test"])
            named.add(k)
            if row["validity"] == "valid":
                found.setdefault(k, []).append((row["tool"], doc.get("module", ""), row["evidence"][:1]))

    groups = [r for r in csv.DictReader(open(groups_csv, encoding="utf-8")) if int(r["idx"]) in wanted]
    missing = wanted - {int(r["idx"]) for r in groups}
    if missing:
        sys.exit(f"group idx not in {groups_csv}: {sorted(missing)}")

    kept_groups, excluded, inputs, nod_all = [], [], set(), set()
    for g in groups:
        keep = []
        for t in [t for t in g["tests"].split("|") if t.strip()]:
            k = key(g["url"], g["sha"], t)
            nod_all.add(k)
            if k in found:
                tools = sorted({tool for tool, _, _ in found[k]})
                excluded.append({
                    "group_idx": g["idx"], "project": g["project"], "url": g["url"], "sha": g["sha"],
                    "module": g["module"], "test": t, "found_by": "+".join(tools),
                    "detect_module": ";".join(sorted({m or "<root>" for _, m, _ in found[k]})),
                    "evidence": " || ".join(e[0] for _, _, e in found[k] if e)})
            else:
                keep.append(t)
                inputs.add(k)
        if keep:
            kept_groups.append({**g, "tests": "|".join(keep)})

    with open(os.path.join(out_dir, "flakesync_groups.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["idx", "project", "url", "sha", "module", "tests"])
        w.writeheader()
        w.writerows(kept_groups)
    cols = ["group_idx", "project", "url", "sha", "module", "test", "found_by", "detect_module", "evidence"]
    with open(os.path.join(out_dir, "excluded_overlap.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(excluded)

    x = set(found)
    run_ps = detect_projects | {key(g["url"], g["sha"], "x.y")[:2] for g in groups}
    idoft = set()
    with open(os.environ["PR_DATA"], encoding="utf-8") as f:
        for r in csv.DictReader(f):
            k = key(r["Project URL"], r["SHA Detected"],
                    r["Fully-Qualified Test Name (packageName.ClassName.methodName)"])
            if k[:2] in run_ps:
                idoft.add(k)
    n_total = len(idoft | x | inputs)
    unchecked = [int(g["idx"]) for g in groups
                 if key(g["url"], g["sha"], "x.y")[:2] + (g["module"].strip("/"),) not in detect_modules]
    counts = {
        "N_total": n_total,
        "X_idflakies_or_nondex": len(x),
        "X_idflakies": len({k for k, v in found.items() if any(t == "iDFlakies" for t, _, _ in v)}),
        "X_nondex": len({k for k, v in found.items() if any(t == "NonDex" for t, _, _ in v)}),
        "Y_flakesync_input": len(inputs),
        "Z": n_total - (len(x) + len(inputs)),
        "N_total_idoft_tests": len(idoft),
        "X_not_in_idoft": len(x - idoft),
        "Z_is": "tests of these projects that no tool found flaky and that FlakeSync did not get",
        "detector_rows_rejected_by_rules": len(named - x),
        "nod_tests_selected": len(nod_all),
        "nod_tests_excluded_overlap": len(nod_all & x),
        "excluded_overlap_csv_rows": len(excluded),
        "nod_tests_whose_project_sha_had_a_detection_run": len({k for k in nod_all if k[:2] in detect_projects}),
        "flakesync_groups_selected": len(groups),
        "flakesync_groups_after_exclusion": len(kept_groups),
        "groups_without_detection_result": unchecked,
    }
    with open(os.path.join(out_dir, "overlap_counts.json"), "w", encoding="utf-8") as f:
        json.dump(counts, f, indent=2)
    print(json.dumps(counts, indent=2), file=sys.stderr)
    print(f"group_idxs={json.dumps(sorted(int(g['idx']) for g in kept_groups))}")
    print(f"n_groups={len(kept_groups)}")


if __name__ == "__main__":
    main()
