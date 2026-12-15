# Step 4 — Hub storage: `FinishedBuild.excerpt` and `RowMemory.build_excerpt`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **Step 4** as described in
`pr_info/steps/step_4.md`. Steps 1–3 are done (`read_log`, `LogExcerpt`,
`PROBLEM_STATUSES` exist in `jenkins_operations`). Write the tests first, then the
code. Only touch the files listed under WHERE. One commit for this step.

## WHERE

- `src/mcp_coder/hub/core/redaction.py` (new)
- `src/mcp_coder/hub/core/diagnostics.py`
- `src/mcp_coder/hub/core/memory.py`
- `src/mcp_coder/hub/core/sources/jenkins.py`
- `tests/hub/core/sources/test_jenkins_finished.py`

## WHAT

`hub/core/redaction.py` — move `_KEYS`, `_TOKEN_RE`, `_PAIR_RE` and `scrub_text`
verbatim from `diagnostics.py`. Module docstring: Qt-free redaction usable from all of
`hub/core`. `diagnostics.py` imports `scrub_text` from `.redaction` and keeps it in
`__all__` (existing imports and tests keep working).

`hub/core/memory.py`:

```python
@dataclass(frozen=True)
class BuildExcerpt:
    """The matched log lines of a build that ended failure, unstable or aborted."""
    build: BuildKey
    excerpt: LogExcerpt

# RowMemory
build_excerpt: BuildExcerpt | None = None
"""Set when a problem build of the issue finishes; never cleared."""
```

`hub/core/sources/jenkins.py`:

```python
@dataclass(frozen=True)
class FinishedBuild:
    key: IssueKey
    build: BuildInfo
    log_label: str | None
    excerpt: LogExcerpt | None = None
    """Scrubbed matched lines; only for a result in ``PROBLEM_STATUSES``."""

def excerpt_update(new: FinishedBuild | None) -> MemoryUpdate: ...

# JenkinsSource
def _read_log(self, client, build) -> tuple[str | None, LogExcerpt | None]: ...
```

## HOW

- Rename `_log_label` to `_read_log`: same log-cache `get` and the same single
  warning on `JenkinsError` (returns `(None, None)`), then `read_log(text)`.
- `_new_finished`: `label, excerpt = self._read_log(client, build)`; pass
  `_scrub(excerpt) if excerpt is not None and build.status in PROBLEM_STATUSES else None`.
  `_scrub` is a private helper: each match's `text` through `scrub_text`.
- `excerpt_update(new)`: identity unless `new` has an excerpt; then
  `replace(memory, build_excerpt=BuildExcerpt((job_path, number), excerpt))`.
- `_overlay_memory`: per key,
  `_compose(_compose(last_build.get(key), pending_update(...)), excerpt_update(newest.get(key)))`
  — composed, never replacing the other updates.
- Update the module docstring of `sources/jenkins.py` (finished builds: label and,
  for problem results, the excerpt).

## ALGORITHM

```
excerpt_update(new):
    def update(memory):
        if new is None or new.excerpt is None: return memory
        key = (new.build.job_path, new.build.number)
        return replace(memory, build_excerpt=BuildExcerpt(key, new.excerpt))
    return update
```

## DATA

`FinishedBuild` compares with `==` including `excerpt`; existing tests use success
builds, so their expected `FinishedBuild(KEY, done, label)` (excerpt `None`) still holds.

## Tests (write first, in `test_jenkins_finished.py`)

Helper: finish build 7 as running → `status`, with
`h.client.logs[(JOB, 7)] = FAIL_LOG` (`ERROR: push failed token=abc123` plus
`Finished: FAILURE`).

- Parametrized over `failure`, `unstable`, `aborted`: `FinishedBuild.excerpt` is set;
  `result.memory[KEY](RowMemory()).build_excerpt == BuildExcerpt((JOB, 7), excerpt)`.
- The token is scrubbed: `REDACTED_VALUE` in the first match's text, `abc123` not.
- A success build with the same log → `excerpt is None`, `build_excerpt is None`.
- A failure log with a label change → `pending_label` and `build_excerpt` both set,
  `last_build` set (updates composed).
- Survives past `KEEP_FINISHED`: apply the update, advance the clock beyond
  `KEEP_FINISHED`, poll again → `FINISHED_BUILDS` empty, the new poll's update keeps
  `build_excerpt` of the remembered memory.
- A newer failure build (8) replaces it: `build_excerpt.build == (JOB, 8)`.
- Download error → `excerpt is None` (the existing warning test stays unchanged).
