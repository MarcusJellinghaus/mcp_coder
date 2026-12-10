# Step 2 — `jenkins` source publishes `STARTED_BUILDS`

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 2), then implement
> `pr_info/steps/step_2.md` only. First move the Jenkins fakes into
> `tests/hub/core/sources/jenkins_fakes.py` and import them in
> `test_jenkins_finished.py` (it must pass unchanged otherwise). Test first: create
> `tests/hub/core/sources/test_jenkins_started.py`, run it (fails), then extend
> `src/mcp_coder/hub/core/sources/jenkins.py`. Do not touch `build_refresh.py`.
> Run mypy, ruff and the targeted pytest (unit filter from CLAUDE.md) for
> `tests/hub/core/sources/test_jenkins_started.py`,
> `tests/hub/core/sources/test_jenkins.py` and
> `tests/hub/core/sources/test_jenkins_finished.py`; all must pass. Format, then one
> commit: `feat(hub): publish started builds from the jenkins source (#1725)`.

## WHERE

- `src/mcp_coder/hub/core/sources/jenkins.py`
  - module docstring: add a short paragraph on started builds
  - new type alias + PartKey next to `FINISHED_BUILDS`
  - new module-level helper `_start_pairs`
  - `JenkinsSource.__init__` and `JenkinsSource.poll`
- `tests/hub/core/sources/jenkins_fakes.py` (new) — shared test helper; fakes moved
  out of `test_jenkins_finished.py`
- `tests/hub/core/sources/test_jenkins_finished.py` — import the fakes from
  `jenkins_fakes` instead of defining them
- `tests/hub/core/sources/test_jenkins_started.py` (new)
- `docs/hub/data-model.md` §3 fact table: one row after the `FINISHED_BUILDS` row

## WHAT

```python
StartKey = tuple[IssueKey, str]
"""``(issue key, step)`` of a queued or running build."""

STARTED_BUILDS: PartKey[frozenset[StartKey]] = PartKey("started_builds")
"""Global fact: queued / running ``(issue, step)`` pairs that appeared after the
baseline; a pair leaves once neither a queue item nor a running build of it is seen."""


def _start_pairs(
    by_issue: Mapping[IssueKey, list[tuple[str, BuildInfo]]],
    queued: Mapping[IssueKey, set[str]],
) -> set[StartKey]:
    """Return the pairs of the running builds and the queue items."""
```

`JenkinsSource.__init__` gains:

```python
self._seen: frozenset[StartKey] = frozenset()
"""Queued / running pairs of the previous poll."""
self._started: frozenset[StartKey] = frozenset()
"""Pairs published as ``STARTED_BUILDS``."""
```

## HOW

- In `poll`, after `by_issue` and `queued` are built and **before**
  `self._previous_paths` is overwritten, compute the new `_started` (algorithm below).
- Add `STARTED_BUILDS: Fact(self._started, now)` to `global_facts`.
- Not-configured branch: also reset `self._seen` and `self._started` to
  `frozenset()`; do not publish `STARTED_BUILDS` there (same as `FINISHED_BUILDS`).
- Running = `build.status == "running"` (includes a waiting build, mapped through its
  `LABEL` parameter by `build_issue`). Unparseable names never map, so never appear.
- Update `poll`'s docstring "Returns" to mention `STARTED_BUILDS`.
- Keep `jenkins.py` under 600 lines (now ~460).

## ALGORITHM

```
current = _start_pairs(by_issue, queued)          # running pairs | queued pairs
def path_read_before(key): ref = ctx.repos.by_full_name(key[0])
                           return ref is not None and ref.executor_job_path in self._previous_paths
self._started = frozenset(p for p in current
                          if p in self._started
                          or (p not in self._seen and path_read_before(p[0])))
self._seen = frozenset(current)
```

First poll: `_previous_paths` is empty → every pair is baseline. Newly read job path:
not in `_previous_paths` → baseline. A pair that disappears drops out of both sets.

## DATA

- `STARTED_BUILDS` fact value: `frozenset[tuple[IssueKey, str]]`, `fetched_at = now`.

## Tests (`test_jenkins_started.py`)

Shared fakes, no copies: move `FakeClient`, `Factory`, `Mtime`, `CacheFactory`,
`Harness` and `_harness` (today `test_jenkins_finished.py:78-165`, plus the constants
they use, e.g. `LABEL_LOG`) into `tests/hub/core/sources/jenkins_fakes.py` (helper
module, not a `test_*` file; rename `_harness` → `make_harness`). Both
`test_jenkins_finished.py` and `test_jenkins_started.py` import them from there.
Extend `FakeClient` there with a settable `summary: ExecutorSummary` attribute,
default `ExecutorSummary(0, 4, 0)` (the current idle server), returned by
`get_executor_summary`; tests set `queued_labels` through it. Build label
`"repo - #5 - implement"`, repo ref `repo` with `executor_job_path=JOB`, `FakeClock`
from `tests.hub.conftest`.

1. First poll with a running build and a queue item → `STARTED_BUILDS` empty; still
   empty on the second poll with the same builds.
2. Poll idle, then a queue item `"repo - #5 - implement"` → `{(KEY, "implement")}`.
3. Same pair: queue item → running build (queue item gone) → still exactly one pair.
4. Running build finishes and nothing is queued → pair gone; a new running build of
   the same step on a later poll → pair listed again.
5. Two steps of the same issue (queue `create-pr`, running `implement`, both new) →
   both pairs.
6. Newly read job path (second repo with another job path added in the context after
   the first poll) with a running build → baseline, not listed; a later new build on
   that path → listed.
7. Unparseable build / queue label → not listed.
8. Jenkins becomes unconfigured (`Factory.client = None`), then configured again with
   a running build → baseline (not listed).
9. `fetched_at` of `STARTED_BUILDS` equals the clock time of the poll.

## Docs

`docs/hub/data-model.md` §3 table, after the `FINISHED_BUILDS` row:

```
| global `STARTED_BUILDS` | `frozenset[tuple[IssueKey, str]]` — `(issue, step)` queued or running, appeared after hub start / first read of the job path; leaves when neither is seen | `sources/jenkins.py` | #1725 |
```
