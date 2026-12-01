# RIDE flaky-test detection — Sanskriti_Tiwari

Logs are in `logs.tar.gz` (`tar -xzf logs.tar.gz`) and the per-test evidence files in `valid_failure_logs.zip`; paths below are inside those archives.

Re-check of Actions run 42876651878 (Nov 2026) with `scripts/parse_failures.py legacy`: the candidate tests come from that run's CSVs, and every row was checked against that run's logs in `logs/`. iDFlakies' `.dtfixingtools` and NonDex's TEST-*.xml were not saved by that run, so rules I3, I4 and the XML part of N3 could not be applied to it. FlakeSync was not re-run, so N_total/X/Y/Z below use all 140 IDoFT NOD inputs as Y.

Modules selected for iDFlakies + NonDex: 100. Build results: install failed: 36, install ok: 40, log folder shared with another SHA: 22, no log folder: 2.
Detection settings recorded in the results: {}.

A test counts as flaky only when `scripts/parse_failures.py` marks it `valid` (see FAILURE_PARSING_REPORT.md). Rejected rows stay in the CSVs with their validity.

| | Flaky tests | New (not in IDoFT) |
|---|---:|---:|
| iDFlakies | 50 | 11 |
| NonDex | 157 | 19 |
| Detected by both | 1 | 1 |
| Unique across both | 206 | 29 |

| Tool | Validity | Rows |
|---|---|---:|
| NonDex | fails_in_clean_run | 49 |
| NonDex | log_overwritten | 153 |
| NonDex | valid | 157 |
| iDFlakies | log_overwritten | 8 |
| iDFlakies | valid | 50 |

## FlakeSync

Tests iDFlakies or NonDex found flaky in this run are removed from the FlakeSync input (`excluded_overlap.csv`, `overlap_counts.json`).

| Count | Tests |
|---|---:|
| N_total | 556 |
| X = found flaky by iDFlakies or NonDex | 206 |
| Y = FlakeSync input | 140 |
| Z = N_total - (X + Y) | 210 |
| NOD tests removed as overlap | 0 |
| NOD tests whose project+SHA had a detection run | 20 of 140 |

Z is: tests iDFlakies/NonDex named that parse_failures.py did not accept, and that are not FlakeSync inputs.

The FlakeSync CSV of that earlier run came from an older FlakeSync flow (before the 10-run baseline and patch checks) and was removed; it stays in git history.

