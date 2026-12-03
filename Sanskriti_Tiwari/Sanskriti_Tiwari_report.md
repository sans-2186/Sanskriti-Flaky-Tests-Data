# RIDE flaky-test detection — Sanskriti_Tiwari

Raw logs: `logs.tar.xz` (`tar -xJf logs.tar.xz`). Per-test evidence: `valid_failure_logs.zip`; evidence paths below are inside it.

Actions run 46763621432 (Dec 1 2026), re-checked locally with scripts/parse_failures.py

Modules selected for iDFlakies + NonDex: 814. Build results: checkout failed: 18, clone failed: 7, install failed: 218, install ok: 567, no_result: 4.
Detection settings recorded in the results: {"idflakies_rounds": "5", "idflakies_timeout_s": "600", "nondex_runs": "3", "nondex_timeout_s": "480"}.

A test counts as flaky only when `scripts/parse_failures.py` marks it `valid` (see FAILURE_PARSING_REPORT.md). Rejected rows stay in the CSVs with their validity.

| | Flaky tests | New (not in IDoFT) |
|---|---:|---:|
| iDFlakies | 213 | 44 |
| NonDex | 2331 | 374 |
| Detected by both | 19 | 0 |
| Unique across both | 2525 | 418 |

| Tool | Validity | Rows |
|---|---|---:|
| FlakeSync | not_a_test_failure | 3 |
| FlakeSync | valid | 3 |
| NonDex | fails_in_clean_run | 7778 |
| NonDex | not_a_test_failure | 10 |
| NonDex | valid | 2384 |
| iDFlakies | not_a_test_failure | 509 |
| iDFlakies | valid | 225 |

## FlakeSync

Tests iDFlakies or NonDex found flaky in this run are removed from the FlakeSync input (`excluded_overlap.csv`, `overlap_counts.json`).

| Count | Tests |
|---|---:|
| N_total | 8782 |
| X = found flaky by iDFlakies or NonDex | 2525 |
| Y = FlakeSync input | 133 |
| Z = N_total - (X + Y) | 6124 |
| NOD tests removed as overlap | 7 |
| NOD groups whose module has no detection result (overlap not checked) | 0 |
| NOD tests whose project+SHA had a detection run | 140 of 140 |

Z is: tests of these projects that no tool found flaky and that FlakeSync did not get.

Input: 140 IDoFT NOD tests in 107 module groups.
FlakeSync settings recorded in the results: {"baseline_runs": 10, "goal_timeout_s": 480, "run_timeout_s": 300, "verify_runs": 10}.

| Status | Tests |
|---|---:|
| install_failed | 46 |
| setup_or_deterministic_failure | 27 |
| not_reproduced | 26 |
| no_concurrent_methods | 12 |
| delaylocs_timeout | 8 |
| excluded_overlap | 7 |
| reproduced_no_patch | 4 |
| clone_failed | 3 |
| flaky_without_delay | 2 |
| reproduced_deltadebug_timeout | 2 |
| concurrentfind_timeout | 1 |
| no_result | 1 |
| not_run_clone_not_clean | 1 |
| **total** | **140** |

Reproduced tests whose delayed failure passed rules F1-F4 (a test failure, not a build or timeout error): not_a_test_failure: 3, valid: 3.

