# Sanskriti Tiwari — Flaky Test Data

**Student:** Sanskriti Tiwari (`sut230001@utdallas.edu`) · **Course:** RIDE

This repository finds flaky tests in IDoFT projects with three tools, one per kind of flakiness, following the course sample flow ([Ride-Flaky-Test-Detection](https://github.com/Reliable-SE-Research/Ride-Flaky-Test-Detection)). The results in `Sanskriti_Tiwari/` come from GitHub Actions run **46763621432** (Dec 1 2026, 4:48–9:44 PM CST) plus re-run **47176986202** (Dec 3 2026, 12:43–1:12 PM CST). The re-run replaced 16 modules whose logs did not upload the first time, and FlakeSync group 95. Both were re-checked locally with the same scripts; the re-run's validity matches the validity computed on the runner.

## What was run

| Tool | Flakiness | Input |
|---|---|---|
| iDFlakies 2.0.0 | order-dependent (OD) | 814 IDoFT modules (`inputs/modules.csv`): for each of the 765 project+SHAs, the module with the most IDoFT ID/OD tests, plus every module with IDoFT NOD tests (464 repositories) |
| NonDex 2.2.1 | implementation-dependent (ID) | the same 814 modules |
| FlakeSync 54ebfa3 | asynchronous (NOD) | 140 IDoFT NOD tests in 107 modules of 62 projects (`inputs/nod_tests.csv`, `inputs/nod_groups.csv`), minus tests iDFlakies or NonDex found flaky |

Workflow `.github/workflows/ride_flow.yml` (runs when `.github/ride_flow_run.json` changes):

1. **detect** (4 modules per job): clone at the IDoFT SHA, `mvn install` of that module only (`-pl <module> -am`) with JDK 8, then 11, then 17 (`scripts/lib_build.sh`, every attempt in `jdk-attempts.log`). Then iDFlakies with 5 rounds (10 min cap) and NonDex with 3 shuffled runs plus one clean run (8 min cap) (`scripts/run_module.sh`).
2. **overlap**: tests iDFlakies or NonDex found flaky are removed from the FlakeSync input (`scripts/exclude_overlap.py`), because the tools are meant to work disjointly.
3. **flakesync** (one job per module): each NOD test first runs 10 times without delay; then concurrent-method search, delay search, delta debugging, critical-point and barrier-point search, and patch generation and verification, each goal capped at 8 min (`scripts/run_flakesync_nod.sh`, `scripts/flakesync_tests.py`).
4. **merge**: `scripts/parse_failures.py` decides which failures count and `scripts/merge_ride_outputs.py` writes the CSVs and reports.

## Which failures count

A test is counted only when its failure is a test failure after a successful build. Build failures, compilation and classpath errors, crashed JVMs, timeouts and OutOfMemoryError are not counted. Every rule and the function that applies it is listed in the header of `scripts/parse_failures.py` and explained, with accepted and rejected examples, in `Sanskriti_Tiwari/FAILURE_PARSING_REPORT.md`. Rejected rows stay in the CSVs with their validity and reason.

## Results (`Sanskriti_Tiwari/`)

- Modules: 567 built, 218 failed to build, 18 failed to check out the SHA, 7 failed to clone, 4 have no result (see problems below). Built with JDK 8: 429, JDK 11: 69, JDK 17: 69.
- Unique flaky tests (project+SHA+test): iDFlakies 212, NonDex 2,327, both 19 (0.75%), all three 0, together 2,520; 417 of them do not appear in IDoFT `pr-data.csv`. Found by all three is the same repository, SHA and test counted by iDFlakies, NonDex and FlakeSync. FlakeSync was run on the 19 tests both detectors counted (`flakesync_on_both.csv`): all 19 passed 10/10 with no delay; 18 did not fail under injected delay; 1 had no concurrent methods. None was counted by FlakeSync.
- Rejected by the rules: NonDex 7,778 rows also failed in the clean (unshuffled) run and 10 were not test failures; iDFlakies 508 rows were not confirmed test failures.
- FlakeSync, 140 input tests: 7 removed as overlap; 6 reproduced with a delay (3 pass the rules; 3 failed only with a timeout and are not counted); 26 not reproduced; 12 had no concurrent methods; 2 were flaky already without delay; 27 failed in setup or deterministically; 47 modules did not build, 3 did not clone and 1 clone was not clean; 9 hit a time cap (8 delay search, 1 concurrent-method search). Every input test has a status. Counts per status are in `Sanskriti_Tiwari_report.md`.
- N_total = 8,777 tests (the 7,665 IDoFT tests of these project+SHAs plus 1,112 flaky tests found that IDoFT does not list for that project+SHA), X = 2,520 (iDFlakies or NonDex), Y = 133 (FlakeSync input), Z = N_total − (X + Y) = 6,124.

Files:

| File | Content |
|---|---|
| `Sanskriti_Tiwari_flaky_tests.csv` | one row per accepted flaky test per module: Tool, Flaky Result (passes / runs in our runs), In pr-data, Project URL, SHA, Module Path, test, Category, Status and PR Link (from pr-data.csv when listed), Notes (evidence file, rules) |
| `Sanskriti_Tiwari_failure_validity.csv` | every candidate any tool reported, with validity, rule, reason and evidence lines |
| `Sanskriti_Tiwari_idflakies.csv`, `_nondex.csv`, `_flakesync.csv` | per-tool rows, sample layout |
| `Sanskriti_Tiwari_per_project.csv`, `_summary.csv`, `table_cells/` | per-module build and counts; summary table cells |
| `excluded_overlap.csv`, `overlap_counts.json` | tests removed from the FlakeSync input; N_total, X, Y, Z |
| `flakesync_on_both.csv` | FlakeSync run on the 19 tests counted by both iDFlakies and NonDex |
| `FAILURE_PARSING_REPORT.md`, `Sanskriti_Tiwari_report.md` | the rules and examples; the run report |
| `valid_failure_logs.zip` | one evidence file per accepted test (BUILD SUCCESS line, failure lines, log excerpt) |
| `logs.tar.xz` | all raw logs (clone, install, iDFlakies, NonDex, each FlakeSync goal); `tar -xJf logs.tar.xz` |
| `code/` | copies of the parsing and counting scripts |
| `REPORT.pdf` | report for presentation, built by `scripts/make_report.py` from the files above, `pr-data.csv` and the raw logs (run details in `inputs/report_run_info.json`); printed with headless Chrome |

## Problems in this run

- On Dec 1, 4 detect jobs could not upload their logs: ctco/cukes writes NonDex reports named `Scenario: ...` and the artifact upload rejects `:`. Run 47176986202 re-ran those 16 modules after `run_module.sh` was fixed to rename such characters. Their rows now have an evidence file and a Flaky Result. Against the Dec 1 runner output, LinShunKang/MyPerf4J lost 1 valid iDFlakies test and swagger-api/swagger-core lost 4 valid NonDex tests; the other 14 modules matched. The CSV uses the Dec 3 results.
- 1 detect job was stopped by GitHub ("runner has received a shutdown signal") on Dec 1 and again on Dec 3, both times during dromara/hutool hutool-core: apache/geronimo-batchee tools/cli, dromara/hutool hutool-core, mock-server/mockserver mockserver-core and twilio/twilio-java have no result.
- FlakeSync group 95 (vert-x3/vertx-rabbitmq-client, `RabbitMQClientReconnectTest#testReconnect`) had no result on Dec 1 because building FlakeSync itself failed (Maven Central did not serve `maven-install-plugin` 3.1.4). The Dec 3 re-run built FlakeSync, then the project install failed on JDK 8, 11 and 17: `io.vertx:vertx-dependencies` SNAPSHOT cannot be downloaded. The row is `install_failed` and is not counted.
- The run's own merge step failed on a file name longer than 255 bytes (an IBM vpc-java-sdk test). The merge was run locally on the run's artifacts with the fixed script; the detection results were re-checked locally and did not change.
- `merge_ride_outputs.py` removed `(...)` but not `[...]` from test names before comparing them with IDoFT, unlike `parse_failures.py`; both now use the same function. 8 NonDex tests of google/TestParameterInjector that IDoFT lists with a `[...]` suffix changed from "not in IDoFT" to "in IDoFT" (new tests 426 → 418). No validity or flaky-test count changed. The Dec 3 re-run then moved that new-name count from 418 to 417.

## Limitations

- 243 of 814 modules (30%) could not be built, checked out or cloned (plus 4 with no result), mostly because their parent POMs, dependencies or Maven plugins can no longer be downloaded or run, even with JDK 8, 11 and 17.
- Short budgets (iDFlakies 5 rounds, NonDex 3 runs, FlakeSync 8 min per goal) can miss flaky tests that fail rarely or need longer searches.
- Three different "not in IDoFT" counts are used: the summary's 417 means the test name is nowhere in pr-data.csv; N_total's 1,112 means not listed for that project+SHA; "In pr-data" in `Sanskriti_Tiwari_flaky_tests.csv` matches repository and test name at any SHA.
- FlakeSync wrote no patch for any reproduced test in this run (4 ended with no `.patch` file, 2 stopped at the delta-debugging time cap), so no patch was verified.

## Earlier runs

An earlier 100-module run (Actions run 42876651878) and an earlier whole-repository run are replaced by this one; both stay in git history and in the `archive/*` tags.
