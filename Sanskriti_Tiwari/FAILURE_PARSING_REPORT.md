# Failure parsing report

Logs are in `logs.tar.gz` (`tar -xzf logs.tar.gz`) and the per-test evidence files in `valid_failure_logs.zip`; paths below are inside those archives.

Re-check of Actions run 42876651878 (Nov 2026) with `scripts/parse_failures.py legacy`: the candidate tests come from that run's CSVs, and every row was checked against that run's logs in `logs/`. iDFlakies' `.dtfixingtools` and NonDex's TEST-*.xml were not saved by that run, so rules I3, I4 and the XML part of N3 could not be applied to it. FlakeSync was not re-run, so N_total/X/Y/Z below use all 140 IDoFT NOD inputs as Y.

## Where failures are parsed

iDFlakies and NonDex failures are parsed in one script, `scripts/parse_failures.py`. Its header comment lists every rule and the function that applies it.

| File | Function | What it parses |
|---|---|---|
| `scripts/parse_failures.py` | `IdfContext` | `idflakies.log`, `idflakies-out/**/flaky-lists.json`, `detection-results/list.txt` |
| `scripts/parse_failures.py` | `NdContext`, `sf_failure`, `sf_summary` | `nondex.log` (split per `nondexExecid=` run), `nondex-out/**/TEST-*.xml`, `failures` files, the `Across all seeds:` lists |
| `scripts/parse_failures.py` | `classify_idf`, `classify_nd` | apply the rules below to each test |
| `scripts/parse_failures.py` | `run_legacy` | re-checks an older run's CSV rows against its logs |

Other scripts do not parse iDFlakies/NonDex failures: `run_module.sh` runs the tools and copies `.dtfixingtools` / `.nondex` into the log folder, `merge_ride_outputs.py` writes these files from the JSON, and `exclude_overlap.py` only reads the validity. FlakeSync's own runs are parsed separately in `scripts/flakesync_tests.py` (`test_outcome` reads surefire XML, `stage_state` reads exit codes and `EXCEPTION_RE` in the goal logs).

## Rules, in plain words

A test counts as flaky (`valid`) only if every rule for its tool holds. Rules are checked in order; the first one that fails decides the validity, and `rule` in the CSV names it. For valid rows `rule` lists every rule that was checked.

| Rule | Function | Meaning |
|---|---|---|
| B1 | `build_ok()` | The module must have installed. `install.log` is only written by `lib_build.sh` after `mvn install` succeeded with one of the JDKs. |
| I1 | `idf_started()` | iDFlakies must have printed `ROUNDS_CALCULATED`. That line comes after iDFlakies compiled the project and ran the tests in their original order, so a failure before it is a compile, dependency or plugin problem, not a test result. |
| I2 | `idf_verified()` | After that line, iDFlakies must print `Verified <test>, status: expected FAILURE/ERROR, got FAILURE/ERROR`: it re-ran the failing order and the test failed again. |
| I3 | `idf_revealed()` | When the `.dtfixingtools` folder was saved, `flaky-lists.json` names the run that revealed the failure, and that run's result file must show the test as FAILURE or ERROR. |
| I4 | `idf_exception()` | The exception iDFlakies printed for the test in that run must not be an infrastructure error (X1). |
| N1 | `nd_started()` | NonDex must have started a surefire run (`nondexExecid=` line). Without it the tool failed while compiling or resolving plugins. |
| N2 | `nd_clean_failure()` | If the test also fails in NonDex's first, clean run (no shuffling), the failure is not caused by NonDex: validity `fails_in_clean_run`, not counted. |
| N3 | `nd_shuffled_failure(), sf_failure(), sf_summary()` | In a shuffled run, surefire must report the test as failed: a per-test `<<< FAILURE!` / `<<< ERROR!` line, an entry in surefire's `Failed tests:` / `Tests in error:` / `Failures:` / `Errors:` summary, or a `<failure>`/`<error>` in a `TEST-*.xml` file. |
| N4 | `nd_exception()` | The exception under that line must not be an infrastructure error (X1). |
| X1 | `infra_reason()` | Infrastructure errors are not test failures: missing classes or methods (NoClassDefFoundError, ClassNotFoundException, NoSuchMethodError, ...), `Unresolved compilation problem`, a crashed forked JVM (SurefireBooterForkException, `The forked VM terminated`), timeouts (TestTimedOutException, TimeoutException, `timed out after`) and OutOfMemoryError. |
| L1 | `run_legacy()` | Only when re-checking an older run: if that run kept no log folder for the row's project+SHA, or wrote two SHAs into one folder, the row cannot be checked and is not counted (`no_log` / `log_overwritten`). |

Validity values: `valid` (counted); `build_failure` (B1, I1 or N1 failed); `not_a_test_failure` (I2, I3, I4, N3 or N4 failed); `fails_in_clean_run` (N2); `log_overwritten` / `no_log` (L1). Rows that are not valid are kept in every CSV and left out of every count.

## Results of the rules

| Tool | Validity | Rule | Rows |
|---|---|---|---:|
| NonDex | fails_in_clean_run | N2 | 49 |
| NonDex | log_overwritten | L1 | 153 |
| NonDex | valid | B1,N1,N3,N4 | 157 |
| iDFlakies | log_overwritten | L1 | 8 |
| iDFlakies | valid | B1,I1,I2 | 50 |

Total rows: 417. Valid: 207.

## Accepted examples

### 1. iDFlakies: `tk.mybatis.mapper.test.able.TestBasicAble.testInsert`

abel533/Mapper @ `3c0b330701`, module base. Validity **valid**, rule `B1,I1,I2`. Reason: .dtfixingtools not saved by this run; I3/I4 not checked.

Full evidence: `valid_failure_logs/iDFlakies/abel533__Mapper__base__3c0b330701__tk.mybatis.mapper.test.able.TestBasicAble.testInsert.txt`

```
INFO: ROUNDS_CALCULATED: Giving tk.mybatis:mapper-modules:1.1.5 5 rounds to run for random-class-method
Verified tk.mybatis.mapper.test.able.TestBasicAble.testInsert, status: expected ERROR, got ERROR
```

### 2. NonDex: `org.platformlambda.core.PostOfficeTest.traceHeaderTest`

Accenture/mercury @ `e659caf000`, module system/platform-core. Validity **valid**, rule `B1,N1,N3,N4`.

Full evidence: `valid_failure_logs/NonDex/Accenture__mercury__system_platform-core__e659caf000__org.platformlambda.core.PostOfficeTest.traceHeaderTest.txt`

```
nondexExecid=3bpExfd0ealcw0QGvH4JtNxWwr0FFvkcfvFgcCrA=
[ERROR] org.platformlambda.core.PostOfficeTest.traceHeaderTest  Time elapsed: 5.004 s  <<< FAILURE!
java.lang.AssertionError
	at org.platformlambda.core.PostOfficeTest.traceHeaderTest(PostOfficeTest.java:721)
	at java.base/jdk.internal.reflect.NativeMethodAccessorImpl.invoke0(Native Method)
	at java.base/jdk.internal.reflect.NativeMethodAccessorImpl.invoke(NativeMethodAccessorImpl.java:62)
	at java.base/jdk.internal.reflect.DelegatingMethodAccessorImpl.invoke(DelegatingMethodAccessorImpl.java:43)
	at java.base/java.lang.reflect.Method.invoke(Method.java:566)
	at org.junit.runners.model.FrameworkMethod$1.runReflectiveCall(FrameworkMethod.java:59)
	at org.junit.internal.runners.model.ReflectiveCallable.run(ReflectiveCallable.java:12)
	at org.junit.runners.model.FrameworkMethod.invokeExplosively(FrameworkMethod.java:56)
	at org.junit.internal.runners.statements.InvokeMethod.evaluate(InvokeMethod.java:17)
	at org.junit.runners.ParentRunner$3.evaluate(ParentRunner.java:306)
	at org.junit.runners.BlockJUnit4ClassRunner$1.evaluate(BlockJUnit4ClassRunner.java:100)
... (2 more lines)
```

### 3. NonDex: `com.alibaba.tamper.ConfigTest.testFileParse`

alibaba/tamper @ `781c159496`, module (root). Validity **valid**, rule `B1,N1,N3,N4`.

Full evidence: `valid_failure_logs/NonDex/alibaba__tamper___root___781c159496__com.alibaba.tamper.ConfigTest.testFileParse.txt`

```
nondexExecid=iK0nT6lmH0wy9WxusGbcvBu9PD2wy+RL00+UW9g9xk8=
  testFileParse(com.alibaba.tamper.ConfigTest)

Tests run: 62, Failures: 2, Errors: 0, Skipped: 0

INFO: Surefire failed when running tests for iK0nT6lmH0wy9WxusGbcvBu9PD2wy+RL00+UW9g9xk8=
INFO: Adding excluded groups to newly created one
INFO: Creating new argline for Surefire
CONFIG: nondexFilter=.*
nondexMode=FULL
nondexSeed=974622
nondexStart=0
nondexEnd=9223372036854775807
nondexPrintstack=false
... (2 more lines)
```

## Rejected examples

### 1. NonDex: `com.amadeus.jenkins.opentracing.SpanStorageTest.testExecutionWithMissingCaches`

AmadeusITGroup/jenkins-opentracing-plugin @ `56cc6cd903`, module (root). Validity **fails_in_clean_run**, rule `N2`. Reason: test also fails in NonDex's clean (unshuffled) execution.

```
--- nondex.log line 387
nondexExecid=clean_wVFwF2xE93LfEGDajDAwZz0z8NFf3vnn6yPnXgaKu0=
...

[ERROR] com.amadeus.jenkins.opentracing.SpanStorageTest.testExecutionWithMissingCaches  Time elapsed: 0.525 s  <<< FAILURE!
java.lang.AssertionError: 

Expecting empty but was:<["failed to clean up memory from Owner[p/1:p #1]"]>
	at com.amadeus.jenkins.opentracing.SpanStorageTest.assertions(SpanStorageTest.java:69)
	at java.base/jdk.internal.reflect.NativeMethodAccessorImpl.invoke0(Native Method)
	at java.base/jdk.internal.reflect.NativeMethodAccessorImpl.invoke(NativeMethodAccessorImpl.java:62)
	at java.base/jdk.internal.reflect.DelegatingMethodAccessorImpl.invoke(DelegatingMethodAccessorImpl.java:43)
```

### 2. NonDex: `com.adobe.cq.wcm.core.components.internal.models.v1.ClientLibrariesImplTest.testGetCategoriesWithInjectedResourceTypesAndInheritance`

adobe/aem-core-wcm-components @ `0efca91f4b`, module bundles/core. Validity **log_overwritten**, rule `L1`. Reason: this project+SHA's log folder was shared with another SHA.

```
(no log lines: this project+SHA's log folder was shared with another SHA)
```

### 3. NonDex: `com.aliyun.tair.tests.mcommand.AliyunRedisCommandTest.iinfoTest`

alibaba/alibabacloud-tairjedis-sdk @ `f6215930b9`, module (root). Validity **fails_in_clean_run**, rule `N2`. Reason: test also fails in NonDex's clean (unshuffled) execution.

```
--- nondex.log line 2037
nondexExecid=clean_cupuxKzMmT2MlnMMCMHSReznmMmbzt5YQOMEIoj4agY=
...

[ERROR] com.aliyun.tair.tests.mcommand.AliyunRedisCommandTest.iinfoTest -- Time elapsed: 0 s <<< ERROR!
java.lang.NullPointerException
	at com.aliyun.tair.tests.mcommand.AliyunRedisCommandTest.iinfoTest(AliyunRedisCommandTest.java:41)
	at java.base/jdk.internal.reflect.NativeMethodAccessorImpl.invoke0(Native Method)
	at java.base/jdk.internal.reflect.NativeMethodAccessorImpl.invoke(NativeMethodAccessorImpl.java:62)
	at java.base/jdk.internal.reflect.DelegatingMethodAccessorImpl.invoke(DelegatingMethodAccessorImpl.java:43)
	at java.base/java.lang.reflect.Method.invoke(Method.java:566)
	at org.junit.runners.model.FrameworkMethod$1.runReflectiveCall(FrameworkMethod.java:59)
```

