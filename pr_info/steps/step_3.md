# Step 3 — Finished-build path: log label, pending label, `FINISHED_BUILDS`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only. Write the tests first, then the code. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## WHERE

- Modified: `src/mcp_coder/hub/core/sources/jenkins.py`
- New: `tests/hub/core/sources/test_jenkins_finished.py`

## WHAT

```python
KEEP_FINISHED = timedelta(hours=2)

@dataclass(frozen=True)
class FinishedBuild:
    key: IssueKey
    build: BuildInfo
    log_label: str | None

FINISHED_BUILDS: PartKey[tuple[FinishedBuild, ...]] = PartKey("finished_builds")

# JenkinsSource.__init__ gains: log_cache_factory: Callable[[], LogCache] = open_log_cache
def _log_label(self, client: JenkinsClient, build: BuildInfo) -> str | None: ...
def pending_update(entry: FinishedBuild, *, is_new: bool,
                   last_fetched: datetime | None) -> MemoryUpdate: ...
```

## HOW

- `open_log_cache()` is called once, lazily, on the first download (`self._logs`).
- `_log_label`: `log_label(self._logs.get(job, number, True, client.get_console_output))`; on `JenkinsError` log one warning (`"Console log of %s #%d unavailable: %s"`) and return `None` — no retry.
- `self._finished: list[FinishedBuild]` holds builds that finished after the baseline; pruned to `build_end(b) >= now - KEEP_FINISHED`.
- Memory per key composes the step-2 `last_build` setter and the pending update of the key's newest `FinishedBuild` in `self._finished` (one function per key in `SourceResult.memory`).
- `last_fetched = ctx.snapshot.repos[ref.name].last_fetched` (missing repo → `None`), captured when building the function.
- Imports: `changed_builds`, `build_end` (`builds`), `log_label`, `current_status`, `IssueRead` (`console_log`), `LogCache`, `open_log_cache` (`log_cache`), `PendingLabel` (`..memory`), `MemoryUpdate` (`..results`).

## ALGORITHM

```
if self._previous is not None:                                 # first successful poll = baseline only
    for b in changed_builds(self._previous, builds):
        if finished(b) and (hit := build_issue(b, repos)) and build_end(b):
            new.append(FinishedBuild(hit[0], b, self._log_label(client, b)))
self._finished = [f for f in self._finished + new if build_end(f.build) >= now - KEEP_FINISHED]
for key, entry in newest entry per key: memory[key] = compose(last_build_fn, pending_update(entry, is_new=entry in new, last_fetched))
global_facts[FINISHED_BUILDS] = Fact(tuple(self._finished), now)
```

`pending_update`:

```
def update(m):
    end = build_end(entry.build); bk = (entry.build.job_path, entry.build.number)
    if is_new and entry.log_label: m = replace(m, pending_label=PendingLabel(entry.log_label, bk, end))
    p = m.pending_label
    if p is None or p.build != bk: return m
    read_at = max of (m.refreshed_at, last_fetched) that are not None, else None
    keep = current_status(p.label, p.build_end, IssueRead([], False, None), read_at) == [p.label]
    return m if keep else replace(m, pending_label=None)
```

## DATA

- `FINISHED_BUILDS` published on every successful configured poll (also the first: empty tuple).
- `PendingLabel(label, build=(job_path, number), build_end)`.
- `updated_at` is never used (always `None` in `IssueRead`).

## Tests (same fake client as step 2 plus `get_console_output` counting calls; `LogCache(tmp_path)` via `log_cache_factory`)

- first poll with finished builds: no download, `FINISHED_BUILDS` empty, no pending label
- second poll with a build turned `running` → `success`: one download, entry in `FINISHED_BUILDS`, memory sets `pending_label` from the log's `Successfully updated issue #5 label: a → status-07:code-review` line
- a build appearing already finished after the baseline counts as a transition
- `status == "unknown"` is not finished
- a third poll does not download again
- overlay clears when `last_fetched` (snapshot repo) or `RowMemory.refreshed_at` is newer than the build end; kept when both are older
- a pending label of another build is left alone
- download raising `JenkinsError` → warning, entry with `log_label=None`, no pending label, no exception
- entry dropped from `FINISHED_BUILDS` 2 h after `build_end` (injected clock)
- `open_log_cache` factory called once across polls
