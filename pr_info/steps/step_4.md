# Step 4 — Wire `LogGrowth` into `JenkinsSource`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` only. Write the tests first, then the code. One commit: tests, implementation and docs of this step.

## WHERE

- `src/mcp_coder/hub/core/sources/jenkins.py`
- Fakes (all three, else the missing method raises `AttributeError` and fails the whole source): `tests/hub/core/sources/jenkins_fakes.py`, `tests/hub/core/sources/test_jenkins.py`, `tests/hub/core/test_engine_jenkins.py`
- New `tests/hub/core/sources/test_jenkins_log_growth.py` (uses `make_harness` / `make_build` from `jenkins_fakes.py`)
- Docs: `docs/hub/data-model.md` §4.7 table (a `log_tail` row), `docs/hub/data-inventory/jenkins.md` (a row for the log growth check: `logText/progressiveText`, every 5 min per running build, one read from 0 per build per hub run)

## WHAT

```python
# JenkinsPart: new last field
    log_tail: LogTail | None = None
    """Log tail of ``running``; ``None`` before its first check or without one."""

# JenkinsSource.__init__: new keyword parameter
    quiet_after: timedelta = QUIET_AFTER,
# → self._growth = LogGrowth(quiet_after)

def _log_checked(
    by_issue: Mapping[IssueKey, list[tuple[str, BuildInfo]]],
) -> list[BuildInfo]:
    """Return the running builds of the issues that have an agent (not unnamed)."""

def _tail_of(running: BuildInfo | None, tails: Mapping[BuildKey, LogTail]) -> LogTail | None:
    """Return the tail of ``running``; ``None`` without one."""
```

## HOW

- In `poll`, after `by_issue` is built: `tails = self._growth.update(client, _log_checked(by_issue), now)`.
- In the facts loop: `JenkinsPart(newest, finished, frozenset(...), running, log_tail=_tail_of(running, tails))`. The helpers keep `poll`'s branch count unchanged (C901 limit 15).
- Module docstring: one paragraph on the log growth check (which builds, every `CHECK_EVERY`, progress errors never fail the source).
- Fakes:
  - `jenkins_fakes.FakeClient`: `self.progress: dict[tuple[str, int], tuple[str, int] | Exception] = {}`, `self.progress_calls: list[tuple[str, int, int]] = []`; `get_console_progress` records the call, raises a scripted exception, else returns `(text, size, True)` (default `("", 0)`).
  - `test_jenkins.FakeClient` and `test_engine_jenkins.FakeClient`: a stub returning `("", 0, True)`; it does not append to `calls`, so existing call assertions stay unchanged.

## ALGORITHM

```
_log_checked(by_issue):
    return [build for pairs in by_issue.values() for _, build in pairs
            if build.status == "running" and not is_unnamed(build.display_name, build.number)]
_tail_of(running, tails):
    return None if running is None else tails.get((running.job_path, running.number))
```

## DATA

`JENKINS` fact value `JenkinsPart(..., log_tail=LogTail | None)`.

## Tests (`test_jenkins_log_growth.py`)

- A running named build: first poll requests `start=0`; after `QUIET_AFTER` + `CHECK_EVERY` with unchanged size (advancing `FakeClock`, polling each `CHECK_EVERY`), the part's `log_tail.quiet_since` is set.
- Growing size → `quiet_since` stays `None`; recovered after quiet → `None` again.
- Exactly one request with `start=0` per build over several polls.
- `make_build` sets `display_name="#N"`, which `is_unnamed` treats as waiting: the running builds of the other tests get a name via `dataclasses.replace(build, display_name="repo - #5 - implement")`. A running build left at `"#N"` (waiting): never requested, `log_tail` `None`.
- A finished build and a build of a repo not in the registry: never requested.
- `get_console_progress` raising `JenkinsError`: the poll still returns `JENKINS` and `EXECUTORS` facts.
- `JenkinsSource(quiet_after=timedelta(minutes=10))` flags after 10 min.
