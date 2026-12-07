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
def pending_update(new: FinishedBuild | None, *,
                   last_fetched: datetime | None) -> MemoryUpdate: ...  # new = this poll's newest new entry of the key
```

## HOW

- `open_log_cache()` is called once, lazily, on the first download (`self._logs`).
- `_log_label`: `log_label(self._logs.get(job, number, True, client.get_console_output))`; on `JenkinsError` log one warning (`"Console log of %s #%d unavailable: %s"`) and return `None` — no retry.
- Baseline per job path: a build whose `job_path` is not in `self._previous_paths` (path not polled in the previous poll, e.g. a repo's `show` toggled on or `executor_job_path` added) is baseline only — no transition, no log download, no `FINISHED_BUILDS` entry, so no `build_refresh`. The first successful poll is the case where every path is new.
- `self._finished: list[FinishedBuild]` holds builds that finished after the baseline; pruned to `build_end(b) >= now - KEEP_FINISHED`.
- `self._overlays: dict[IssueKey, datetime]` — keys whose `pending_label` this source set, mapped to that build's end. Every poll emits the clear function for each of them, also after the entry left `_finished`; a key is dropped once the `last_fetched` passed to its function is newer than the stored end (that merge clears the overlay).
- Memory per key composes the step-2 `last_build` setter and `pending_update` (set for the key's newest new `FinishedBuild`, clear for any key in `_finished` or `_overlays`); one function per key in `SourceResult.memory`.
- `last_fetched = ctx.snapshot.repos[ref.name].last_fetched` (missing repo → `None`), captured when building the function.
- Not-configured path (step 2's early return, which also resets the baseline): the result still carries `memory` with the read-time clear function (`pending_update(None, last_fetched=...)`) for every key in `_overlays`. Keys are dropped from `_overlays` the same way as below, so pending labels do not stay on rows while Jenkins is not configured. No downloads and no `FINISHED_BUILDS` publish on that path.
- Imports: `changed_builds`, `build_end` (`builds`), `log_label`, `current_status`, `IssueRead` (`console_log`), `LogCache`, `open_log_cache` (`log_cache`), `PendingLabel` (`..memory`), `MemoryUpdate` (`..results`).

## ALGORITHM

```
if self._previous is not None:                                 # first successful poll = baseline only
    for b in changed_builds(self._previous, builds):
        if b.job_path not in self._previous_paths: continue    # path new to this poll = baseline only
        if finished(b) and (hit := build_issue(b, repos)) and build_end(b):
            new.append(FinishedBuild(hit[0], b, self._log_label(client, b)))
self._finished = [f for f in self._finished + new if build_end(f.build) >= now - KEEP_FINISHED]
for f in new with a log_label: self._overlays[f.key] = build_end(f.build)
for key in keys of self._finished ∪ self._overlays:
    memory[key] = compose(last_build_fn, pending_update(newest entry of key in new or None, last_fetched=...))
    if key in self._overlays and last_fetched and last_fetched > self._overlays[key]: del self._overlays[key]
global_facts[FINISHED_BUILDS] = Fact(tuple(self._finished), now)
```

`pending_update`:

```
def update(m):
    if new and new.log_label:
        m = replace(m, pending_label=PendingLabel(new.log_label, (new.build.job_path, new.build.number), build_end(new.build)))
    p = m.pending_label
    if p is None or p.build_end is None: return m              # any overlay with a build end, whichever build set it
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
- an older build's overlay is cleared by the read-time check after a newer build of the same issue has finished (newer log without label change), and after the older entry aged out of `_finished` (key still in `_overlays`); the key leaves `_overlays` once `last_fetched` passes its build end
- a job path that joins the polled set after the first poll (second repo with its own `executor_job_path`): its already-finished builds cause no download, no `FINISHED_BUILDS` entry and no pending label; a build of that path finishing on the next poll does
- credentials removed, then restored: the not-configured poll emits the clear function for an overlay key (overlay dropped once `last_fetched` is newer than the build end); the first poll after the restore is baseline only — builds that finished while unconfigured cause no download, no `FINISHED_BUILDS` entry and no pending label
- download raising `JenkinsError` → warning, entry with `log_label=None`, no pending label, no exception
- entry dropped from `FINISHED_BUILDS` 2 h after `build_end` (injected clock)
- `open_log_cache` factory called once across polls
