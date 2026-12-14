# Results

| Tool | Subject | Paper | This run |
|---|---|---|---|
| 12 plain reruns | apache/commons-exec | 0 flaky of 30 reruns | 0 flaky of 55 tests |
| ChaosAPI, 11 strategies | apache/commons-exec | 5 flaky | 5 flaky, 0 shared with reruns |
| 12 plain reruns | tootallnate/java-websocket | 19 flaky of 30 reruns | 6 flaky of 145 tests |
| ChaosAPI, 11 strategies | tootallnate/java-websocket | 22 flaky | 23 flaky, 5 shared with reruns |
| 12 plain reruns | jknack/handlebars.java | 0 flaky of 30 reruns | 0 flaky of 543 tests |
| ChaosAPI, 11 strategies | jknack/handlebars.java | 5 flaky | 6 flaky, 0 shared with reruns |
| 12 plain reruns | ninjaframework/ninja | 1 flaky of 30 reruns | 1 flaky of 307 tests |
| ChaosAPI, 11 strategies | ninjaframework/ninja | 1 flaky | 1 flaky, 1 shared with reruns |
| 12 plain reruns | zxing/zxing | 0 flaky of 30 reruns | 1 flaky of 345 tests |
| ChaosAPI, 11 strategies | zxing/zxing | 6 flaky | 6 flaky, 1 shared with reruns |
| FlakeSync | Accenture/mercury MulticastTest#routingTest | | plain 10 of 10 pass, patched 10 of 10 pass |
| FlakeSync | apache/incubator-uniffle GrpcServerTest#testGrpcExecutorPool | | plain 9 of 10 pass, patched 9 of 10 pass |
| FlakeSync | davidmoten/rxjava2-extras FlowablesTest#testCache | | plain 10 of 10 pass, no patch file |
| FlakeSync | davidmoten/rxjava2-extras TransformersTest#testBufferMaxCountAndTimeoutAsyncCountWins | | plain 10 of 10 pass, no patch file |
| FlakeSync | flaxsearch/luwak TestPartitionMatcher#testParallelSlowLog | | plain 0 of 10 pass, no barrier point |
| FlakeSync | nlighten/tomcat_exporter TomcatServletMetricsFilterTest#testServletRequestMetrics | | plain 10 of 10 pass, patched 0 of 3 pass, 3 stopped at 300 seconds |

FlakeSync rows have no paper number because the six tests come from testscripts/input/inputs.csv in the FlakeSync repository.

The runs used macOS 15.5 on Intel with Temurin JDK 1.8.0_514 and Maven 3.9.9, and the ChaosAPI paper used Ubuntu 20.04 with JDK 8u442 and Maven 3.9.6. The paper used 30 reruns per project without ChaosAPI and this run used 12, so the rerun rows compare unequal samples. Other programs kept the machine load average between 4 and 48 during the runs, which can add timing failures.

A test counts as flaky by ChaosAPI after a failure in at least one of the 11 single strategy runs, and shared with reruns means the same test also failed in at least one plain rerun. Two tests fail in all 12 plain reruns on this machine and are left out, Issue661Test#initializationError in java-websocket and MessageSourceHelperTest in handlebars.java. Strategy S9 with shorter sleeps found all 5 commons-exec tests, and S11 with shorter socket timeouts found 22 of the 23 java-websocket tests. S7 with the Turkish locale found 5 of the 6 handlebars.java tests, and S1 with the maximum random value found 5 of the 6 zxing tests. The file results/chaosapi.csv lists each flaky test with the strategies that failed the test.

The FlakeSync patches for mercury and tomcat_exporter add `resetExecutions()` as the first line of the test method, but the @BeforeClass method already started the code at the critical point, so the counter stays at 0 and the added `Thread.yield()` loop never ends. The tomcat_exporter test reached the 300 second limit in 3 of 3 patched runs. FlakeSync ran twice on the mercury test and wrote two different patches, the first with the loop in the test thread at line 67 of the patched test, where 2 of 2 patched runs were still inside the loop after 12 minutes. The second patch put the loop at line 58 inside a callback, where the patched test passes only because completion.poll times out, and the time from the log line "started in worker pool" to the log line "is correct" was 0.14 to 0.39 seconds in 10 plain runs and 5.02 to 5.03 seconds in 10 patched runs. The folder results/thread-dumps holds the main thread stack of one stuck mercury run and one stuck tomcat_exporter run.

The uniffle patch leaves the failure count unchanged, because the queue size assertion at GrpcServerTest line 78 fails in 1 of 10 runs before the patch and in 1 of 10 runs after the patch.

Both rxjava2-extras tests get the critical point io.reactivex.internal.schedulers.ScheduledRunnable line 57, which is inside the RxJava jar. The patch goal then prints an IOException for the missing Java file of that class and still ends with BUILD SUCCESS and no patch file.

The luwak test fails in 10 of 10 plain runs on this machine because query 2 takes 2.02 to 2.62 ms against the 2 ms slow log limit, so FlakeSync has no passing run and finds no barrier point.

The uniffle build needs -Dremoteresources.skip=true because Apache no longer hosts apache-incubator-disclaimer-resource-bundle 1.2-SNAPSHOT. The handlebars.java clone needs git submodule update --init, or 116 of the 544 tests are missing. The zxing commit builds only with -pl core on this machine because module zxingorg fails. The mercury build runs the tests even with -DskipTests, so the build needs -Dmaven.test.failure.ignore=true.

ChaosAPI with json=true wrote 5.4 GB of logs and 3,244,555 events in one zxing run with S1, so detect.py now sets json=false and log=/dev/null.

FlakyGuard was not run because the artifact page https://sites.google.com/view/flakyguard states that the open source release is not finished.
