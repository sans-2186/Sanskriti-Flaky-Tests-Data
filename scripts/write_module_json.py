#!/usr/bin/env python3
"""Result JSON for one module, read only from the clone and the logs of this run.

iDFlakies: .dtfixingtools/**/flaky-lists.json ("dts") and list.txt.
NonDex: the "Across all seeds:" block of nondex.log and .nondex/*/failures.
Files that exist but cannot be read are listed in parse_errors.
"""

import json
import os
import re
import sys

(clone, log_dir, out, name, url, sha, head_sha, module, build, jdk,
 idf_rc, idf_sec, nd_rc, nd_sec, idf_rounds, idf_timeout, nd_runs, nd_timeout) = sys.argv[1:]

TEST_RE = re.compile(r"^[\w$]+(\.[\w$]+)+$")
errors = []


def canon(t):
    return t.strip().replace("#", ".").split("(")[0].strip()


idf, nd = set(), set()
if build == "install ok":
    for dirpath, _, filenames in os.walk(clone):
        if ".dtfixingtools" not in dirpath.replace("\\", "/"):
            continue
        for fn in filenames:
            path = os.path.join(dirpath, fn)
            if fn == "flaky-lists.json":
                try:
                    data = json.load(open(path, encoding="utf-8"))
                except (OSError, ValueError) as e:
                    errors.append(f"{path}: {e}")
                    continue
                for item in data.get("dts") or []:
                    n = canon(item.get("name", "") if isinstance(item, dict) else str(item))
                    if TEST_RE.match(n):
                        idf.add(n)
            elif fn == "list.txt":
                for line in open(path, encoding="utf-8", errors="replace"):
                    n = canon(line)
                    if TEST_RE.match(n):
                        idf.add(n)

    nd_log = os.path.join(log_dir, "nondex.log")
    if os.path.isfile(nd_log):
        parts = open(nd_log, encoding="utf-8", errors="replace").read().split("Across all seeds:")
        if len(parts) > 1:
            for line in parts[-1].splitlines():
                raw = re.sub(r"^\[INFO\]\s*", "", line).strip()
                if not raw:
                    continue
                n = canon(raw)
                if not TEST_RE.match(n):
                    break
                nd.add(n)
    for dirpath, _, filenames in os.walk(clone):
        if ".nondex" in dirpath.replace("\\", "/") and "failures" in filenames:
            for line in open(os.path.join(dirpath, "failures"), encoding="utf-8", errors="replace"):
                n = canon(line)
                if TEST_RE.match(n):
                    nd.add(n)


def run_note(rc, sec):
    return f"rc={rc} seconds={sec}" if rc != "" else ""


doc = {
    "project": name,
    "url": url,
    "sha": sha,
    "checked_out_sha": head_sha,
    "module": module,
    "build": build,
    "jdk": jdk,
    "log_dir": log_dir,
    "settings": {
        "idflakies_rounds": idf_rounds, "idflakies_timeout_s": idf_timeout,
        "nondex_runs": nd_runs, "nondex_timeout_s": nd_timeout,
    },
    "idflakies": sorted(idf),
    "nondex": sorted(nd),
    "idflakies_run": run_note(idf_rc, idf_sec),
    "nondex_run": run_note(nd_rc, nd_sec),
    "parse_errors": errors,
}
json.dump(doc, open(out, "w"), indent=2)
print(f"{name} module={module or '<root>'} build={build} jdk={jdk} idf={len(idf)} nd={len(nd)}")
