# Step 2 — Jenkins source: builds, executors, `last_build`, baseline, credentials

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only. Write the tests first, then the code. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## WHERE

- New: `src/mcp_coder/hub/core/sources/jenkins.py`
- New: `tests/hub/core/sources/test_jenkins.py`
- Modified: `src/mcp_coder/hub/core/sources/__init__.py` (append `JenkinsSource()` to `SOURCES`)
- Modified: `tests/hub/core/test_app.py::test_sources_are_registered` (add `JenkinsSource`)

## WHAT

```python
SOURCE_NAME = "jenkins"
RECENT_LIMIT = 50

@dataclass(frozen=True)
class JenkinsPart:
    newest: BuildInfo | None
    finished_by_step: Mapping[str, BuildInfo]
    queued: frozenset[str]

@dataclass(frozen=True)
class JenkinsExecutors:
    summary: ExecutorSummary
    waiting: BuildInfo | None

JENKINS: PartKey[JenkinsPart] = PartKey(SOURCE_NAME)
EXECUTORS: PartKey[JenkinsExecutors] = PartKey("executors")

def build_issue(build: BuildInfo, repos: RepoRegistry) -> tuple[IssueKey, str] | None:
    """(issue key, step) from LABEL, else display name; None for test / unnamed builds."""

class JenkinsSource:
    name = SOURCE_NAME
    cost: Literal["local"] = "local"
    interval = timedelta(seconds=10)
    after: tuple[str, ...] = ()

    def __init__(self, *, client_factory: Callable[[], JenkinsClient] = create_jenkins_client,
                 config_mtime: Callable[[], float | None] = _config_mtime,
                 clock: Callable[[], datetime] = utc_now) -> None: ...
    def enabled(self, settings: Settings) -> bool: ...   # always True
    def poll(self, ctx: PollContext) -> SourceResult: ...
```

`_config_mtime()` returns `get_config_file_path().stat().st_mtime`, `None` on `OSError`.
`utc_now` from `..rate_budget`; `create_jenkins_client` from `mcp_coder.jenkins_operations.client`.

## HOW

- Imports only from `mcp_coder.jenkins_operations` (`client`, `models`, `executor.parse_build_name`, `executor.is_unnamed`, `builds.changed_builds`). Never `jenkins_tools` (step 1's contract).
- Client cache: `_client()` re-runs `client_factory()` only when `config_mtime()` differs from the cached value; `ValueError` (not configured) caches `None`. Environment variables are read by `create_jenkins_client` itself.
- Errors from the client (`JenkinsError`) propagate: the engine logs, sets `Fact.error` on `JENKINS` / `EXECUTORS` and `SourceState.last_error`.
- Baseline record for step 3: `self._previous: list[BuildInfo] | None`, set to the builds of every successful poll (`None` until the first one), and `self._previous_paths: frozenset[str]`, the job paths that poll queried. Step 2 only stores them.

## ALGORITHM

```
client = self._client(); now = clock()
if client is None:                                            # not configured
    self._previous = None; self._previous_paths = frozenset()   # credentials back -> next poll is baseline only
    return SourceResult(global_facts={EXECUTORS: Fact(None, now)})   # step 3 adds the overlay-clear memory here
summary = client.get_executor_summary()                       # computer, then queue
paths = distinct executor_job_path of shown refs (settings repos.<name>.show) that have one
builds = client.get_builds_overview(paths, RECENT_LIMIT) if paths else []
group builds by build_issue(); queued steps from summary.queued_labels via parse_build_name + registry
keys = issues with a build ∪ issues with a queue item
facts[key] = Fact(JenkinsPart(newest, newest finished per step, queued_steps), now) for every key in keys
  # queue-only key (dispatched, no build yet): JenkinsPart(newest=None, finished_by_step={}, queued={step}),
  # so step 8 sees its queued_steps and does not fire M1 while the build waits in the queue
memory[key] = set last_build=newest (keys with a newest build only)
waiting = oldest running build with is_unnamed(display_name, number); self._previous = builds; self._previous_paths = frozenset(paths)
```

## DATA

- `SourceResult(facts=..., global_facts={EXECUTORS: Fact(JenkinsExecutors(summary, waiting), now)}, memory={key: fn})`.
- Memory function: `lambda m: dataclasses.replace(m, last_build=newest)` — plain overwrite, only for keys with a newest build.
- `build_issue`: `parse_build_name(build.label or build.display_name)`; `registry.by_name(parsed.repo)` → `(ref.full_name, parsed.issue)`; `None` when unparsable or repo unknown.
- "Finished" = `status not in ("running", "unknown")`.

## Tests (fake client class with `get_executor_summary`, `get_builds_overview` recording calls; `BuildInfo` built in the test module)

- call order per poll: summary first, then one `get_builds_overview` with the distinct paths of shown repos and `recent_limit=50`; hidden repos and repos without `executor_job_path` not queried; no paths → no overview call
- running build with `LABEL` maps to its issue; display-name fallback; test build (`<repo> - <branch> - test`) and unknown repo map to nothing
- `JenkinsPart.newest`, `finished_by_step` (newest per step), `queued` from `queued_labels`
- key that exists only in the queue (no build) → `JenkinsPart(newest=None, finished_by_step={}, queued=frozenset({"implement"}))`, no memory function
- unnamed running build with `LABEL` → row fact; oldest unnamed → `EXECUTORS.waiting`
- memory function sets `last_build`
- not configured (factory raises `ValueError`) → `EXECUTORS` `Fact(None)` without error, no row facts; factory called once while mtime unchanged, again after mtime change
- credentials removed, then restored (mtime changes twice): the not-configured poll resets `_previous` to `None` and `_previous_paths` to empty; the first poll after the restore stores a fresh baseline
- `JenkinsError` from the client propagates
- `test_sources_are_registered` lists `JenkinsSource`
