# Snapshot of the full run (partial)

The per-test evidence files are in `valid_failure_logs.zip` (paths below are inside it). The raw logs of this partial run are in the run's Actions artifacts; the final results will include `logs.tar.gz`.

Taken 5:20 PM CST from Actions run 46763621432 (all 814 IDoFT modules, started 4:48 PM CST). Only the detection jobs finished at that time are included: **84 of 814 modules** (64 repositories). FlakeSync starts after all detection jobs, so it has no results in this snapshot. Every module was re-checked with `scripts/parse_failures.py` (the TA's rules).

## Modules

| Build | Modules |
|---|---:|
| install ok | 49 |
| install failed | 34 |
| clone failed | 1 |

## Flaky tests (failure seen after BUILD SUCCESS)

| | Tests |
|---|---:|
| iDFlakies rows accepted | 7 |
| iDFlakies rows rejected | 4 |
| NonDex rows accepted | 233 |
| NonDex rows rejected (fails without shuffling, or not a test failure) | 82 |
| Rows in `Sanskriti_Tiwari_flaky_tests.csv` | 240 |
| of which listed in IDoFT pr-data (same repo and test) | 198 |
| of which not in IDoFT pr-data | 42 |

Categories: ID 233, OD-Vic 7.

## N_total, X, Y, Z (over the project+SHAs in this snapshot)

| | Tests |
|---|---:|
| N_total (IDoFT tests of these project+SHAs, plus new tests found) | 989 |
| X = found flaky by iDFlakies or NonDex | 237 |
| Y = FlakeSync input | not run yet |
| N_total - X | 752 |

X counts unique project+SHA+test; the CSV has one row per module, so a test found in two modules has two rows.

## Projects with the most flaky tests

| Project | Tests |
|---|---:|
| alibaba/innodb-java-reader | 45 |
| spring-cloud/spring-cloud-consul | 35 |
| GoogleCloudPlatform/spring-cloud-gcp | 30 |
| alibaba/fastjson | 26 |
| raphw/byte-buddy | 17 |
| adobe/aem-core-wcm-components | 12 |
| apache/nifi | 10 |
| abel533/Mapper | 8 |

## Examples (evidence from the logs)

**iDFlakies** `io.elasticjob.lite.internal.instance.ShutdownListenerManagerTest.assertIsShutdownAlready` (apache/shardingsphere-elasticjob): pass 9/11, OD-Vic

```
idflakies.log:23: INFO: ROUNDS_CALCULATED: Giving io.elasticjob:elastic-job-lite:3.0.0.M1-SNAPSHOT 5 rounds to run for random-class-method
idflakies.log:83: Verified io.elasticjob.lite.internal.instance.ShutdownListenerManagerTest.assertIsShutdownAlready, status: expected ERROR, got ERROR
idflakies-out/elastic-job-lite-core/.dtfixingtools/test-runs/results/1796165664795-029d4dd4-7c40-4c5d-b058-ed144f793fd4: io.elasticjob.lite.internal.instance.ShutdownListenerManagerTest.assertIsShutdownAlready result=ERR
idflakies-out/elastic-job-lite-core/.dtfixingtools/test-runs/results/1796165407837-3d5840e6-8115-4122-ac47-6dfa16a94735: io.elasticjob.lite.internal.instance.ShutdownListenerManagerTest.assertIsShutdownAlready result=PAS
```

**iDFlakies** `io.elasticjob.lite.internal.schedule.JobRegistryTest.assertGetCurrentShardingTotalCountIfNull` (apache/shardingsphere-elasticjob): pass 5/11, OD-Vic

```
idflakies.log:24: INFO: ROUNDS_CALCULATED: Giving io.elasticjob:elastic-job-lite:3.0.0.M1-SNAPSHOT 5 rounds to run for random-class-method
idflakies.log:73: Verified io.elasticjob.lite.internal.schedule.JobRegistryTest.assertGetCurrentShardingTotalCountIfNull, status: expected ERROR, got ERROR
idflakies.log:83: Verified io.elasticjob.lite.internal.schedule.JobRegistryTest.assertGetCurrentShardingTotalCountIfNull, status: expected ERROR, got ERROR
idflakies-out/elastic-job-lite-core/.dtfixingtools/test-runs/results/1796165882847-38fef8b2-d4b0-4b57-b329-a64944cde356: io.elasticjob.lite.internal.schedule.JobRegistryTest.assertGetCurrentShardingTotalCountIfNull resul
```

**NonDex** `org.springframework.cloud.consul.discovery.ConsulDiscoveryClientQueryTagsTests.singleTagSpecifiedOnServerListQueryTagsProperty` (spring-cloud/spring-cloud-consul): pass 1/3, ID

```
nondex.log:72045: [ERROR] org.springframework.cloud.consul.discovery.ConsulDiscoveryClientQueryTagsTests.singleTagSpecifiedOnServerListQueryTagsProperty -- Time elapsed: 0.197 s <<< FAILURE!
nondex.log:113007: [ERROR] org.springframework.cloud.consul.discovery.ConsulDiscoveryClientQueryTagsTests.singleTagSpecifiedOnServerListQueryTagsProperty -- Time elapsed: 0.268 s <<< FAILURE!
nondex-out/spring-cloud-consul-discovery/.nondex/4ZfOGfKWF9koLZtaKQZOvuEp+dJOHuw5ltxzKxQBybM=/TEST-org.springframework.cloud.consul.discovery.ConsulDiscoveryClientQueryTagsTests.xml: java.lang.AssertionError:
Expecting:
```

**NonDex** `org.springframework.cloud.consul.discovery.ConsulDiscoveryClientQueryTagsTests.emptyTagSpecifiedOnServerListQueryTagsProperty` (spring-cloud/spring-cloud-consul): pass 1/3, ID

```
nondex.log:73107: [ERROR] org.springframework.cloud.consul.discovery.ConsulDiscoveryClientQueryTagsTests.emptyTagSpecifiedOnServerListQueryTagsProperty -- Time elapsed: 0.207 s <<< FAILURE!
nondex.log:114069: [ERROR] org.springframework.cloud.consul.discovery.ConsulDiscoveryClientQueryTagsTests.emptyTagSpecifiedOnServerListQueryTagsProperty -- Time elapsed: 0.207 s <<< FAILURE!
nondex-out/spring-cloud-consul-discovery/.nondex/4ZfOGfKWF9koLZtaKQZOvuEp+dJOHuw5ltxzKxQBybM=/TEST-org.springframework.cloud.consul.discovery.ConsulDiscoveryClientQueryTagsTests.xml: java.lang.AssertionError:
Expecting:
```

## Limitations

- Partial: 84 of 814 modules; the counts will change when the run finishes.
- FlakeSync (107 NOD groups, 140 tests) runs after detection; no FlakeSync numbers here.
- Modules that do not build with JDK 8, 11 or 17 are not tested (mostly parent POMs or plugins that can no longer be downloaded or run).
- iDFlakies runs 5 rounds (10 min cap) and NonDex 3 runs (8 min cap) per module, so slower or rarer flaky tests can be missed.
