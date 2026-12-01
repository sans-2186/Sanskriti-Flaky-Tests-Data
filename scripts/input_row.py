#!/usr/bin/env python3
"""input_row.py CSV IDX -> shell assignments (URL, SHA, MODULE, SLUG, TESTS) for eval."""

import csv
import shlex
import sys

path, idx = sys.argv[1], sys.argv[2]
for row in csv.DictReader(open(path, encoding="utf-8")):
    if row["idx"] == idx:
        # The SHA is part of the folder name: one project can be an input at two SHAs.
        slug = (row["project"].replace("/", "__") + "__" + (row["module"].replace("/", "@") or "root")
                + "__" + row["sha"][:10])
        for key, val in (("URL", row["url"]), ("SHA", row["sha"]), ("MODULE", row["module"]),
                         ("SLUG", slug), ("TESTS", row.get("tests", ""))):
            print(f"{key}={shlex.quote(val)}")
        sys.exit(0)
sys.exit(f"idx {idx} not found in {path}")
