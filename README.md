# RIDE Flaky Test Detection

**Sanskriti Tiwari** (`sut230001@utdallas.edu`)

The result files are in `Sanskriti_Tiwari/`.

| | Flaky tests | New (not in IDoFT) |
|---|---:|---:|
| iDFlakies | 212 | 43 |
| NonDex | 2,327 | 374 |
| Detected by both | 19 | 0 |
| Detected by all three | 0 | 0 |
| Unique across both | 2,520 | 417 |

| File | What it is |
|---|---|
| `Sanskriti_Tiwari_summary.csv` | the table above |
| `Sanskriti_Tiwari_flaky_tests.csv` | one row per counted test: Tool, Flaky Result, project, SHA, test |
| `Sanskriti_Tiwari_idflakies.csv` | iDFlakies |
| `Sanskriti_Tiwari_nondex.csv` | NonDex |
| `Sanskriti_Tiwari_flakesync.csv` | FlakeSync |
| `Sanskriti_Tiwari_per_project.csv` | one row per module |
| `Sanskriti_Tiwari_report.md` | how the run was counted |
| `REPORT.pdf` | the report |
| `Sanskriti_Tiwari_idflakies_unique.csv` | 212 unique iDFlakies tests |
| `Sanskriti_Tiwari_nondex_unique.csv` | 2,327 unique NonDex tests |
| `Sanskriti_Tiwari_flakesync_unique.csv` | 3 unique FlakeSync tests |
| `Sanskriti_Tiwari_unique_by_tool.csv` | those three lists in one file, with a Tool column |
| `Sanskriti_Tiwari_not_in_idoft.csv` | 457 counted tests whose repository and test name are not in IDoFT, in the Tool / Flaky Result sheet |
| `Sanskriti_Tiwari_not_in_idoft_logs.zip` | the evidence log for each of those 457 rows |
| `Sanskriti_Tiwari_iDFlakies_not_in_idoft.csv` | 44 iDFlakies tests not in IDoFT |
| `Sanskriti_Tiwari_iDFlakies_not_in_idoft_logs.zip` | evidence logs for those 44 |
| `Sanskriti_Tiwari_NonDex_not_in_idoft.csv` | 413 NonDex tests not in IDoFT |
| `Sanskriti_Tiwari_NonDex_not_in_idoft_logs.zip` | evidence logs for those 413 |
| `Sanskriti_Tiwari_FlakeSync_not_in_idoft.csv` | FlakeSync tests not in IDoFT (none; header only) |
| `Sanskriti_Tiwari_FlakeSync_not_in_idoft_logs.zip` | no FlakeSync evidence, because none of the 3 counted tests are outside IDoFT |

Logs, the evidence zip, and the scripts that produced these files are on branch `fix/flakesync-valid`.
