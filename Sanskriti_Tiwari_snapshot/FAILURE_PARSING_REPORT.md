# Failure parsing report

The per-test evidence files are in `valid_failure_logs.zip` (paths below are inside it). The raw logs of this partial run are in the run's Actions artifacts; the final results will include `logs.tar.gz`.

## Where failures are parsed

iDFlakies and NonDex failures are parsed in one script, `scripts/parse_failures.py`. Its header comment lists every rule and the function that applies it.

| File | Function | What it parses |
|---|---|---|
| `scripts/parse_failures.py` | `IdfContext` | `idflakies.log`, `idflakies-out/**/flaky-lists.json`, `detection-results/list.txt` |
| `scripts/parse_failures.py` | `NdContext`, `sf_failure`, `sf_summary` | `nondex.log` (split per `nondexExecid=` run), `nondex-out/**/TEST-*.xml`, `failures` files, the `Across all seeds:` lists |
| `scripts/parse_failures.py` | `classify_idf`, `classify_nd` | apply the rules below to each test |
| `scripts/parse_failures.py` | `classify_flakesync` | FlakeSync's `install.log`, `delaylocs.log`, `delayed_failure.txt` for each reproduced test |
| `scripts/parse_failures.py` | `run_legacy` | re-checks an older run's CSV rows against its logs |
| `scripts/merge_ride_outputs.py` | `write_flaky_tests_csv` | `Sanskriti_Tiwari_flaky_tests.csv`: one row per valid flaky test in IDoFT layout; Status and PR Link only from pr-data.csv |
| `scripts/merge_ride_outputs.py` | `main` | counts: only rows with validity `valid` are counted; a test found in two modules or by both tools is counted once |

Copies of these scripts are in `code/` next to this report.

Other scripts do not decide what counts as a failure: `run_module.sh` runs the tools and copies `.dtfixingtools` / `.nondex` into the log folder, `merge_ride_outputs.py` writes these files from the JSON, and `exclude_overlap.py` only reads the validity. FlakeSync's own runs are parsed separately in `scripts/flakesync_tests.py` (`test_outcome` reads surefire XML, `stage_state` reads exit codes and `EXCEPTION_RE` in the goal logs).

## Rules, in plain words

A test counts as flaky (`valid`) only if every rule for its tool holds. Rules are checked in order; the first one that fails decides the validity, and `rule` in the CSV names it. For valid rows `rule` lists every rule that was checked.

| Rule | Function | Meaning |
|---|---|---|
| B1 | `build_ok()` | The module must have installed. `install.log` is only written by `lib_build.sh` after `mvn install` succeeded with one of the JDKs. |
| I1 | `idf_started()` | iDFlakies must have printed `ROUNDS_CALCULATED`. That line comes after iDFlakies compiled the project and ran the tests in their original order, so a failure before it is a compile, dependency or plugin problem, not a test result. |
| I2 | `idf_verified()` | After that line, iDFlakies must print `Verified <test>, status: expected FAILURE/ERROR, got FAILURE/ERROR`: it re-ran the failing order and the test failed again. |
| I3 | `idf_revealed()` | When the `.dtfixingtools` folder was saved: `flaky-lists.json` names two runs, the test in its intended order and in the order iDFlakies found. In one run's result file the test must be FAILURE or ERROR, and in the other PASS. |
| I4 | `idf_exception()` | The exception iDFlakies printed for the test in the failing run must not be an infrastructure error (X1). If the test method is not in the stack trace (async tests), the exception is found by the top frame in the run's result file. |
| N1 | `nd_started()` | NonDex must have started a surefire run (`nondexExecid=` line). Without it the tool failed while compiling or resolving plugins. |
| N2 | `nd_clean_failure()` | If the test also fails in NonDex's first, clean run (no shuffling), the failure is not caused by NonDex: validity `fails_in_clean_run`, not counted. |
| N3 | `nd_shuffled_failure(), sf_failure(), sf_summary()` | In a shuffled run, surefire must report the test as failed: a per-test `<<< FAILURE!` / `<<< ERROR!` line, an entry in surefire's `Failed tests:` / `Tests in error:` / `Failures:` / `Errors:` summary, or a `<failure>`/`<error>` in a `TEST-*.xml` file. |
| N4 | `nd_exception()` | The exception under that line must not be an infrastructure error (X1). |
| X1 | `infra_reason()` | Infrastructure errors are not test failures: missing classes or methods (NoClassDefFoundError, ClassNotFoundException, NoSuchMethodError, ...), `Unresolved compilation problem`, a crashed forked JVM (SurefireBooterForkException, `The forked VM terminated`), timeouts (TestTimedOutException, TimeoutException, `timed out after`) and OutOfMemoryError. |
| F1 | `classify_flakesync()` | FlakeSync (only tests with a `reproduced*` status): the module's `install.log` must end in BUILD SUCCESS. |
| F2 | `classify_flakesync()` | Without any delay the test passed 10 of 10 runs, so the failure needs FlakeSync's delay. |
| F3 | `classify_flakesync()` | A delayed run's surefire XML shows the test as failed (`delayed_failure.txt`, written by `test_outcome()` in `flakesync_tests.py`), and `delaylocs.log` has `Surefire failed when running tests for <that run> with delay: D`. |
| F4 | `classify_flakesync()` | That exception is not an infrastructure error (X1), e.g. a TimeoutException is not counted. |
| R1 | `idf_pass_count()` | Flaky Result of an iDFlakies test: passes / runs over every saved iDFlakies run that ran it. Category OD-Vic if it failed in the revealed order, OD-Brit if in the intended order. |
| R2 | `nd_pass_count()` | Flaky Result of a NonDex test: passes / shuffled executions that ran it (from the TEST-*.xml reports). Category ID. |
| R3 | `classify_flakesync()` | Flaky Result of a FlakeSync test: passes without delay, then the delay it failed with. Category NOD. |
| L1 | `run_legacy()` | Only when re-checking an older run: if that run kept no log folder for the row's project+SHA, or wrote two SHAs into one folder, the row cannot be checked and is not counted (`no_log` / `log_overwritten`). |

Validity values: `valid` (counted); `build_failure` (B1, I1, N1 or F1 failed); `not_a_test_failure` (I2, I3, I4, N3, N4, F2, F3 or F4 failed); `fails_in_clean_run` (N2); `log_overwritten` / `no_log` (L1). Rows that are not valid are kept in every CSV and left out of every count.

## Results of the rules

| Tool | Validity | Rule | Rows |
|---|---|---|---:|
| NonDex | fails_in_clean_run | N2 | 82 |
| NonDex | valid | B1,N1,N3,N4 | 233 |
| iDFlakies | not_a_test_failure | I2 | 4 |
| iDFlakies | valid | B1,I1,I2,I3,I4 | 7 |

Total rows: 326. Valid: 240.

## Accepted examples

### 1. iDFlakies: `com.alibaba.nacos.api.naming.pojo.healthcheck.HealthCheckerFactoryTest.testDeserializeExtend`

alibaba/nacos @ `525672272e`, module api. Validity **valid**, rule `B1,I1,I2,I3,I4`.

Full evidence: `valid_failure_logs/iDFlakies/alibaba__nacos__api__525672272e__com.alibaba.nacos.api.naming.pojo.healthcheck.HealthCheckerFactoryTest.testDeserializeExtend.txt`

```
INFO: ROUNDS_CALCULATED: Giving com.alibaba.nacos:nacos-all:1.4.0-SNAPSHOT 5 rounds to run for random-class-method
Verified com.alibaba.nacos.api.naming.pojo.healthcheck.HealthCheckerFactoryTest.testDeserializeExtend, status: expected ERROR, got ERROR

--- idflakies-out/api/.dtfixingtools/test-runs/output/1796165380649-7e8eb20d-0d34-4852-a8f6-51d5c791f286
java.lang.AssertionError: expected:<class com.alibaba.nacos.api.naming.pojo.healthcheck.TestChecker> but was:<class com.alibaba.nacos.api.naming.pojo.healthcheck.AbstractHealthChecker$None>
	at org.junit.Assert.fail(Assert.java:88)
	at org.junit.Assert.failNotEquals(Assert.java:834)
	at org.junit.Assert.assertEquals(Assert.java:118)
	at org.junit.Assert.assertEquals(Assert.java:144)
	at com.alibaba.nacos.api.naming.pojo.healthcheck.HealthCheckerFactoryTest.testDeserializeExtend(HealthCheckerFactoryTest.java:53)
```

### 2. NonDex: `org.platformlambda.core.PostOfficeTest.traceHeaderTest`

Accenture/mercury @ `e659caf000`, module system/platform-core. Validity **valid**, rule `B1,N1,N3,N4`.

Full evidence: `valid_failure_logs/NonDex/Accenture__mercury__system_platform-core__e659caf000__org.platformlambda.core.PostOfficeTest.traceHeaderTest.txt`

```
nondexExecid=JGFmXvbqAKmdgUPd3dkahYfxCH4N2cNWfa4zao40A=
[ERROR] org.platformlambda.core.PostOfficeTest.traceHeaderTest  Time elapsed: 5.003 s  <<< FAILURE!
java.lang.AssertionError
	at org.platformlambda.core.PostOfficeTest.traceHeaderTest(PostOfficeTest.java:721)
	at sun.reflect.NativeMethodAccessorImpl.invoke0(Native Method)
	at sun.reflect.NativeMethodAccessorImpl.invoke(NativeMethodAccessorImpl.java:62)
	at sun.reflect.DelegatingMethodAccessorImpl.invoke(DelegatingMethodAccessorImpl.java:43)
	at java.lang.reflect.Method.invoke(Method.java:498)
	at org.junit.runners.model.FrameworkMethod$1.runReflectiveCall(FrameworkMethod.java:59)
	at org.junit.internal.runners.model.ReflectiveCallable.run(ReflectiveCallable.java:12)
	at org.junit.runners.model.FrameworkMethod.invokeExplosively(FrameworkMethod.java:56)
	at org.junit.internal.runners.statements.InvokeMethod.evaluate(InvokeMethod.java:17)
	at org.junit.runners.ParentRunner$3.evaluate(ParentRunner.java:306)
	at org.junit.runners.BlockJUnit4ClassRunner$1.evaluate(BlockJUnit4ClassRunner.java:100)
... (2 more lines)
```

### 3. NonDex: `com.intuit.wasabi.experimentobjects.ExperimentBatchTest.testHashCode`

intuit/wasabi @ `eaac73406a`, module modules/assignment-objects. Validity **valid**, rule `B1,N1,N3,N4`.

Full evidence: `valid_failure_logs/NonDex/intuit__wasabi__modules_assignment-objects__eaac73406a__com.intuit.wasabi.experimentobjects.ExperimentBatchTest.testHashCode.txt`

```
nondexExecid=22LSEPYvhkkWTkLLqJikiXh46aWDPO8mutH0pqqsE=
Failed tests:   testHashCode(com.intuit.wasabi.experimentobjects.ExperimentBatchTest): expected:<235898042> but was:<-1151974502>
  testHashCode(com.intuit.wasabi.experimentobjects.ExperimentPageTest): expected:<-1271397325> but was:<200417395>
  testHashCode(com.intuit.wasabi.experimentobjects.PageExperimentTest): expected:<-1172380388> but was:<-522057556>

Tests run: 61, Failures: 3, Errors: 0, Skipped: 0

INFO: Surefire failed when running tests for 22LSEPYvhkkWTkLLqJikiXh46aWDPO8mutH0pqqsE=
INFO: Adding excluded groups to newly created one
INFO: Creating new argline for Surefire
CONFIG: nondexFilter=.*
nondexMode=FULL
nondexSeed=1016066
nondexStart=0
... (2 more lines)
```

## Rejected examples

### 1. NonDex: `com.google.cloud.tools.appengine.operations.CloudSdkTest.testValidateAppEngineJavaComponents`

GoogleCloudPlatform/appengine-plugins-core @ `2da5cb0ce8`, module (root). Validity **fails_in_clean_run**, rule `N2`. Reason: test also fails in NonDex's clean (unshuffled) execution.

```
--- nondex.log line 476
nondexExecid=clean_8qMIlHG+F8pggt+bwEll4P1Bss9fZwfP64sw9eKMGlA=
...
[ERROR] Tests run: 15, Failures: 0, Errors: 1, Skipped: 0, Time elapsed: 0.051 s <<< FAILURE! - in com.google.cloud.tools.appengine.operations.CloudSdkTest
[ERROR] testValidateAppEngineJavaComponents(com.google.cloud.tools.appengine.operations.CloudSdkTest)  Time elapsed: 0.003 s  <<< ERROR!
com.google.cloud.tools.appengine.operations.cloudsdk.AppEngineJavaComponentsNotInstalledException: Validation Error: Java App Engine components not installed. Fix by running 'gcloud components install app-engine-java' on ...
	at com.google.cloud.tools.appengine.operations.CloudSdkTest.testValidateAppEngineJavaComponents(CloudSdkTest.java:136)

[INFO] Running com.google.cloud.tools.appengine.operations.AppCfgTest
[INFO] Tests run: 1, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.071 s - in com.google.cloud.tools.appengine.operations.AppCfgTest
[INFO] Running com.google.cloud.tools.appengine.operations.GcloudTest
[INFO] Tests run: 1, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.113 s - in com.google.cloud.tools.appengine.operations.GcloudTest
```

### 2. iDFlakies: `org.apache.nifi.nar.NarUnpackerTest.testUnpackNars`

apache/nifi @ `6b188636ff`, module nifi-nar-bundles/nifi-standard-services/nifi-record-serialization-services-bundle/nifi-record-serialization-services. Validity **not_a_test_failure**, rule `I2`. Reason: no 'Verified ... expected FAILURE/ERROR, got FAILURE/ERROR' line for this test.

```
(no log lines: no 'Verified ... expected FAILURE/ERROR, got FAILURE/ERROR' line for this test)
```

### 3. NonDex: `com.alibaba.json.bvt.bug.Bug_for_issue_447.test_for_issue`

alibaba/fastjson @ `37ed66bcaa`, module (root). Validity **fails_in_clean_run**, rule `N2`. Reason: test also fails in NonDex's clean (unshuffled) execution.

```
--- nondex.log line 9567
nondexExecid=clean_jyKhZHD9AQ9uxAt8EowQgzaBkPtYC+tjqLzXUeizK2g=
...
[ERROR] Tests run: 1, Failures: 1, Errors: 0, Skipped: 0, Time elapsed: 0 s <<< FAILURE! - in com.alibaba.json.bvt.bug.Bug_for_issue_447
[ERROR] com.alibaba.json.bvt.bug.Bug_for_issue_447.test_for_issue  Time elapsed: 0 s  <<< FAILURE!
org.junit.ComparisonFailure: expected:<...ateDate":"2016-04-14[ 00:00:]00"}> but was:<...ateDate":"2016-04-14[T00:00:00.0000000]00"}>
	at com.alibaba.json.bvt.bug.Bug_for_issue_447.test_for_issue(Bug_for_issue_447.java:34)

[INFO] Running com.alibaba.json.bvt.bug.Bug_for_chengchao_1
[INFO] Tests run: 1, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.003 s - in com.alibaba.json.bvt.bug.Bug_for_chengchao_1
[INFO] Running com.alibaba.json.bvt.bug.Bug_for_melin
[INFO] Tests run: 2, Failures: 0, Errors: 0, Skipped: 0, Time elapsed: 0.003 s - in com.alibaba.json.bvt.bug.Bug_for_melin
```

