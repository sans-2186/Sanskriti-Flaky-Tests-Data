#!/usr/bin/env python3
"""Read .github/ride_flow_run.json and print GitHub step outputs.

  {"detect": [idx, ...] | "all" | [], "flakesync": [idx, ...] | "all" | [], "commit_dir": ""}

Indexes refer to the idx column of inputs/modules.csv and inputs/nod_groups.csv.
Unknown indexes or keys stop the run.
"""

import csv
import json
import re
import sys

cfg = json.load(open(sys.argv[1], encoding="utf-8"))
unknown = set(cfg) - {"detect", "flakesync", "commit_dir", "_comment"}
if unknown:
    sys.exit(f"unknown keys in run file: {sorted(unknown)}")


def pick(key, path):
    valid = [int(r["idx"]) for r in csv.DictReader(open(path, encoding="utf-8"))]
    want = cfg.get(key, [])
    if want == "all":
        return valid
    if not isinstance(want, list) or not all(isinstance(i, int) for i in want):
        sys.exit(f"{key} must be \"all\" or a list of integers")
    bad = sorted(set(want) - set(valid))
    if bad:
        sys.exit(f"{key}: no such idx in {path}: {bad}")
    return sorted(set(want))


detect = pick("detect", "inputs/modules.csv")
groups = pick("flakesync", "inputs/nod_groups.csv")
commit_dir = cfg.get("commit_dir", "")
if commit_dir and not re.fullmatch(r"[A-Za-z0-9_-]+", commit_dir):
    sys.exit("commit_dir must be a single folder name")

# GitHub allows 256 jobs per matrix, so each detect job runs several modules.
# Interleaved, so modules of one repository (next to each other in the list) land in different jobs.
PER_JOB = 4
n_chunks = min(256, -(-len(detect) // PER_JOB))
chunks = [{"c": i, "idxs": " ".join(str(x) for x in detect[i::n_chunks])} for i in range(n_chunks)]

print(f"detect_idxs={json.dumps(detect)}")
print(f"detect_chunks={json.dumps(chunks)}")
print(f"group_idxs={json.dumps(groups)}")
print(f"n_detect={len(detect)}")
print(f"n_groups={len(groups)}")
print(f"commit_dir={commit_dir}")
