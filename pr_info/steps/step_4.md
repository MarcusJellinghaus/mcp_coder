# Step 4 — Engine tests: blocked Jenkins poll, rate limit does not pause Jenkins

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` only. This step adds tests only; if a test fails, fix the Jenkins source (not the engine) unless the engine contradicts the summary — then write one line to `pr_info/.blocked.txt` and stop. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## WHERE

- New: `tests/hub/core/test_engine_jenkins.py`

## WHAT

Two engine tests with a real `JenkinsSource` (fake client injected) next to `FakeSource`s, built with the `engine_factory` fixture, a `FakeClock` and a `SnapshotRecorder` (pattern: `tests/hub/core/test_engine_rate_limit.py`, helpers `_start`, `_idle`, `wait_for`).

```python
def test_blocked_jenkins_poll_does_not_delay_other_publishes(engine_factory): ...
def test_github_rate_limit_does_not_pause_the_jenkins_source(engine_factory): ...
def test_failed_jenkins_poll_marks_facts_with_error(engine_factory): ...
```

## HOW

- Blocking client: `get_executor_summary` waits on a `threading.Event` (bounded `wait(5)`); the test releases it at the end.
- Registry: `make_registry("repo")` with a `RepoRef` that has `executor_job_path="A/Executor"` (`dataclasses.replace(make_repo_ref("repo"), executor_job_path=...)`).
- Inject the client through `JenkinsSource(client_factory=lambda: fake, config_mtime=lambda: 1.0)`.

## ALGORITHM

```
blocked: start engine with JenkinsSource(blocking) + FakeSource("other"); wait until jenkins is running
         other.result = SourceResult(global_facts={G: Fact(1, NOW)}); engine.refresh("other")
         recorder.wait(snapshot has G) while jenkins still running -> passes; release gate
rate limit: FakeSource("gh", cost="github") raises GitHubRateLimitError -> engine paused
         clock.advance(interval); engine.tick(); wait until the fake client saw one more poll
failed poll: client raises JenkinsError after one good poll -> JENKINS / EXECUTORS facts carry error, sources["jenkins"].last_error set, last_ok kept
```

## DATA

No production data structures; assertions on `HubSnapshot.global_facts`, `HubSnapshot.sources["jenkins"]`, `HubSnapshot.paused_until` and the fake client's call count.
