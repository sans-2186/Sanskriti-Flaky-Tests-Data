# Failure parsing report

Actions run 46763621432 (Dec 1, 2026) for 794 modules and 106 FlakeSync groups. Actions run 47176986202 (Dec 3, 2026) replaced 16 modules whose logs did not upload (116, 117, 120, 121, 320, 321, 324, 325, 524, 525, 528, 529, 728, 729, 732, 733) and FlakeSync group 95. Re-checked locally with scripts/parse_failures.py; the re-run's own validity matches.

## Where failures are parsed

iDFlakies, NonDex and FlakeSync failures are checked in one script, `scripts/parse_failures.py`. Its header comment lists every rule and the function that applies it.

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
| FlakeSync | not_a_test_failure | F4 | 3 |
| FlakeSync | valid | F1,F2,F3,F4 | 3 |
| NonDex | fails_in_clean_run | N2 | 7778 |
| NonDex | not_a_test_failure | N3 | 1 |
| NonDex | not_a_test_failure | N4 | 9 |
| NonDex | valid | B1,N1,N3,N4 | 2380 |
| iDFlakies | not_a_test_failure | I2 | 323 |
| iDFlakies | not_a_test_failure | I3 | 180 |
| iDFlakies | not_a_test_failure | I4 | 5 |
| iDFlakies | valid | B1,I1,I2,I3 | 2 |
| iDFlakies | valid | B1,I1,I2,I3,I4 | 222 |

Total rows: 10906. Valid: 2607.

## Accepted examples

### 1. iDFlakies: `org.broadleafcommerce.common.file.service.FileSystemFileServiceProviderTest.testBuildFileName`

BroadleafCommerce/BroadleafCommerce @ `735ecc72e6`, module common. Validity **valid**, rule `B1,I1,I2,I3,I4`.

Full evidence: `valid_failure_logs/iDFlakies/BroadleafCommerce__BroadleafCommerce__common__735ecc72e6__org.broadleafcommerce.common.file.service.FileSystemFileServiceProviderTest.testBuildFileName.txt`

```
INFO: ROUNDS_CALCULATED: Giving org.broadleafcommerce:broadleaf:6.2.7-SNAPSHOT 5 rounds to run for random-class-method
Verified org.broadleafcommerce.common.file.service.FileSystemFileServiceProviderTest.testBuildFileName, status: expected ERROR, got ERROR

--- idflakies-out/common/.dtfixingtools/test-runs/output/1796168550632-6810eddb-40e2-4df2-aaed-f5643bf69d55
junit.framework.ComparisonFailure: expected:</tmp/test/[f4/site-256/]35/ec/myproductimage...> but was:</tmp/test/[]35/ec/myproductimage...>
	at junit.framework.Assert.assertEquals(Assert.java:100)
	at junit.framework.Assert.assertEquals(Assert.java:107)
	at junit.framework.TestCase.assertEquals(TestCase.java:260)
	at org.broadleafcommerce.common.file.service.FileSystemFileServiceProviderTest.testBuildFileName(FileSystemFileServiceProviderTest.java:61)
```

### 2. NonDex: `org.platformlambda.core.util.DataModelTest.eventEnvelopeSpecialAttributeTest`

Accenture/mercury @ `6b744cdbb2`, module extensions/rest-automation-lib. Validity **valid**, rule `B1,N1,N3,N4`.

Full evidence: `valid_failure_logs/NonDex/Accenture__mercury__extensions_rest-automation-lib__6b744cdbb2__org.platformlambda.core.util.DataModelTest.eventEnvelopeSpecialAttributeTest.txt`

```
nondexExecid=z3Y+LK7jNXX48dfNjLo9se43T9SyZr6YA8cQUXmkZx4=
[ERROR] eventEnvelopeSpecialAttributeTest(org.platformlambda.core.util.DataModelTest)  Time elapsed: 0.003 s  <<< FAILURE!
org.junit.ComparisonFailure: expected:<{long_number=0, n[umber=0, name=hello world]}> but was:<{long_number=0, n[ame=hello world, number=0]}>
	at org.platformlambda.core.util.DataModelTest.eventEnvelopeSpecialAttributeTest(DataModelTest.java:238)

2026-12-01 23:48:34.493 INFO  org.platformlambda.core.util.SimpleCache:169 [] Stopped
2026-12-01 23:48:34.565 INFO  org.platformlambda.core.util.ManagedCache:197 [] Stopped
2026-12-01 23:48:34.595 INFO  org.platformlambda.core.system.ObjectStreamIO:259 [] Stopped
2026-12-01 23:48:34.937 INFO  org.platformlambda.core.util.ElasticQueue:401 [] Commit log stopped - com.sleepycat.je.Database@7ea3a1a8
2026-12-01 23:48:34.966 INFO  org.platformlambda.core.util.ElasticQueue:166 [] Holding area /tmp/reactive/platform-core-20261201a2d66ba2e1514deda11b56a2c9016a86 cleared
[INFO] 
[INFO] Results:
[INFO] 
[ERROR] Failures: 
... (2 more lines)
```

### 3. NonDex: `com.ibm.cloud.is.vpc.v1.model.BareMetalServerNetworkAttachmentPrototypeVirtualNetworkInterfaceVirtualNetworkInterfacePrototypeBareMetalServerNetworkAttachmentContextTest.testBareMetalServerNetworkAttachmentPrototypeVirtualNetworkInterfaceVirtualNetworkInterfacePrototypeBareMetalServerNetworkAttachmentContext`

IBM/vpc-java-sdk @ `507bae6ab1`, module modules/vpc. Validity **valid**, rule `B1,N1,N3,N4`.

Full evidence: `valid_failure_logs/NonDex/IBM__vpc-java-sdk__modules_vpc__507bae6ab1__com.ibm.cloud.is.vpc.v1.model.BareMetalServerNetworkAttachmentPrototypeVirtualNetworkInterfaceVirtualNetworkInterfacePrototypeBareMetalS__09960f07cf.txt`

```
nondexExecid=nzfIHdenVuilkCEyA4DwPU4FkxXLPkco1pu9jh5Y4HM=
[ERROR] com.ibm.cloud.is.vpc.v1.model.BareMetalServerNetworkAttachmentPrototypeVirtualNetworkInterfaceVirtualNetworkInterfacePrototypeBareMetalServerNetworkAttachmentContextTest.testBareMetalServerNetworkAttachmentProtot ...
java.lang.AssertionError: 
expected [{
  "auto_delete": false,
  "name": "my-reserved-ip",
  "address": "10.0.0.5"
}] but found [{
  "address": "10.0.0.5",
  "name": "my-reserved-ip",
  "auto_delete": false
}]
	at org.testng.Assert.fail(Assert.java:111)
	at org.testng.Assert.failNotEquals(Assert.java:1590)
... (2 more lines)
```

## Rejected examples

### 1. iDFlakies: `org.fnlp.nlp.cn.tag.CWSTaggerTest.testTagString`

FudanNLP/fnlp @ `ce258f3e4a`, module fnlp-core. Validity **not_a_test_failure**, rule `I3`. Reason: result files do not show the test failing in one order and passing in the other.

```
--- idflakies.log line 27
INFO: No timeout specified. Using randomize.rounds: 5
INFO: ROUNDS_CALCULATED: Giving org.fnlp:fnlp-core:2.1-SNAPSHOT 5 rounds to run for random-class-method
INFO: Locating tests...
INFO: Located 35 tests. Time taken: 0.1830000877380371 seconds
INFO: Using original order in path: /tmp/tmp.0yL8Ib9wal/repo/fnlp-core/.dtfixingtools/original-order
INFO: Getting original order by parsing logs. ignoreExisting set to: false
INFO: Using original order in path: /tmp/tmp.0yL8Ib9wal/repo/fnlp-core/.dtfixingtools/original-order
[INFO] Getting original results (35 tests).
INFO: No passing order for tests (3 runs). Continuing anyway with last run.
```

### 2. NonDex: `org.apache.beam.it.gcp.dataflow.FlexTemplateDataflowJobResourceManagerTest.testBuildMavenStageCommand`

GoogleCloudPlatform/DataflowTemplates @ `8c035b9a1a`, module v1. Validity **fails_in_clean_run**, rule `N2`. Reason: test also fails in NonDex's clean (unshuffled) execution.

```
--- nondex.log line 1200
nondexExecid=clean_KTwcBDl7tfraLrFvmqYpRsw6LwJj4a02zu5xmlUlTU=
...
[ERROR] Tests run: 1, Failures: 0, Errors: 1, Skipped: 0, Time elapsed: 0.006 s <<< FAILURE! - in org.apache.beam.it.gcp.dataflow.FlexTemplateDataflowJobResourceManagerTest
[ERROR] testBuildMavenStageCommand(org.apache.beam.it.gcp.dataflow.FlexTemplateDataflowJobResourceManagerTest)  Time elapsed: 0.006 s  <<< ERROR!
org.mockito.exceptions.base.MockitoException: 

Mockito cannot mock this class: class org.apache.beam.it.gcp.dataflow.FlexTemplateDataflowJobResourceManager.

If you're not sure why you're getting this error, please open an issue on GitHub.


```

### 3. iDFlakies: `BehaviorTests.CookieTest.willManageCookiesByDefault`

Kong/unirest-java @ `36e7480d61`, module unirest. Validity **not_a_test_failure**, rule `I3`. Reason: result files do not show the test failing in one order and passing in the other.

```
--- idflakies.log line 40
INFO: No timeout specified. Using randomize.rounds: 5
INFO: ROUNDS_CALCULATED: Giving com.konghq:unirest-java-parent:3.11.06-SNAPSHOT 5 rounds to run for random-class-method
INFO: Locating tests...
INFO: Located 0 tests. Time taken: 0.03699994087219238 seconds
INFO: Module is not using a supported test framework (probably not JUnit), or there is no test.
---------------------------------------------------
Message was:
Module is not using a supported test framework (probably not JUnit), or there is no test.
TRY_COPY_ALL_FAILING_TEST_OUTPUT
```

