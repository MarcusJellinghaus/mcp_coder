# Step 3 — Pure adapter `watch_stuck.py` and its table tests

## LLM prompt

Read `pr_info/steps/summary.md` (design changes 2 and 4) and this file. Implement step 3 only: add
`Entry.status_first_seen_at` and the `Entry.read_at` property to `watch_issues.py`, create
`jenkins_tools/watch_stuck.py` with `stuck_check`, and write `tests/jenkins_tools/test_watch_stuck.py`
first (table tests). `watch.py` is not touched in this step. Run format, pylint, mypy, pytest (fast unit
set), tach, lint-imports, vulture; commit once.

Precondition: `mcp_coder.jenkins_operations.label_mismatch` exports `check_label_mismatch`,
`MismatchFacts`, `MismatchResult`, `StepBuild` with the fields listed in the issue (#1586,
"Dependencies / references"). If it does not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/jenkins_tools/watch_issues.py` — `Entry`
- Create `src/mcp_coder/jenkins_tools/watch_stuck.py`
- Create `tests/jenkins_tools/test_watch_stuck.py`
- `tests/jenkins_tools/test_watch_issues.py` — `Entry.read_at` property test

## WHAT

```python
# watch_issues.Entry — new field and property
status_first_seen_at: datetime | None = None  # wall clock, aware: when the shown label was first seen

@property
def read_at(self) -> datetime | None:
    """When the issue was last read (the issue cache's last check); None before a read."""
    return self.last_read.read_at if self.last_read is not None else None
```

```python
# watch_stuck.py
def stuck_check(
    entry: Entry,
    labels: Labels,
    builds: list[BuildInfo],
    now: datetime,
    waiting: Callable[[], bool] | None,
) -> MismatchResult | None:
    """Apply check_label_mismatch to a watch entry while its own build is not running.

    Args:
        entry: The entry; uses shown, status_first_seen_at and read_at
        labels: Result of load_labels (category of the label)
        builds: The entry's builds from the latest listing, newest first
        now: The watch's utcnow()
        waiting: Whether an executor build waits for an agent (repo.waiting bound
            to the client); None when no executor job is known

    Returns:
        The fired rule (M1, M3, waiting; M2 cannot fire with running=None), or
        None: rule silent, no single shown label, or no first-seen time yet
    """
```

Private helper:

```python
def _finished(builds: list[BuildInfo]) -> dict[str, StepBuild]:
    """Newest finished build per step; builds without a parsable name or end are skipped."""
```

## HOW

- Imports: `check_label_mismatch`, `MismatchFacts`, `MismatchResult`, `StepBuild` from
  `mcp_coder.jenkins_operations.label_mismatch`; `build_end` from `jenkins_operations.builds`;
  `parse_build_name` from `jenkins_operations.executor`; the three lookups from
  `mcp_coder.config.workflow_mapping`; `Entry` from `.watch_issues`; `Labels` from `.watch_labels`.
  No import of `watch` (circular).
- Pure: no clock, no I/O except the `waiting` callback.
- Module docstring: what the adapter fills (status/category from labels.json, step/dispatch/busy from
  the lookups, `running=None` because the watch evaluates only while the entry's own build is not
  running, `executors=None`, a waiting executor build counted as the entry's own step queued because
  the waiting build is unnamed).

## ALGORITHM

```
if not entry.shown or len(entry.shown) != 1 or entry.status_first_seen_at is None: return None
label = entry.shown[0]; step = STEP_OF_LABEL.get(label)
facts = MismatchFacts(label, labels.workflow.get(label, {}).get("category"), step,
    DISPATCH_OF_STEP.get(step) if step else None, BUSY_OF_STEP.get(step) if step else None,
    running=None, queued_steps=frozenset(), finished=_finished(builds), reachable=True,
    executors=None, status_first_seen_at=entry.status_first_seen_at, issue_read_at=entry.read_at, now=now)
result = check_label_mismatch(facts)
if result and result.kind in ("M1", "waiting") and step and waiting is not None and waiting():
    result = check_label_mismatch(dataclasses.replace(facts, queued_steps=frozenset({step})))
return result
```

`_finished`: for each build (newest first) with `status not in ("running", "unknown")`,
`parse_build_name(display_name)` not None and `build_end(b)` not None →
`setdefault(step, StepBuild(step, b.number, b.timestamp, end, b.status, BUSY_OF_STEP.get(step)))`.

## Tests (write first) — `tests/jenkins_tools/test_watch_stuck.py`

Table tests (`pytest.mark.parametrize`) with fixed aware datetimes, `load_labels()`, builds named
`repo - #43 - <step> - #<n>`, `Entry("", 43, prefix="repo")` with `shown`, `status_first_seen_at`
and `last_read=IssueRead([...], False, None, read_at=...)` set explicitly. `waiting` is a recording
fake (list of calls), never a bare `MagicMock`.

Cases:
- busy label (`status-06:implementing`), no builds, grace passed → M1 `no build running, label is stuck`
- busy label, grace not passed → None
- busy label, finished implement build, read after its end, grace passed → M1 whose reason contains
  `; last implement build #<n> ended success ` (do not hard-code the local time)
- busy label, finished build, read **before** its end → None (M1 waits for a read after the end)
- busy label, M1 first, `waiting()` True → None (queued step = own step); `waiting` called once
- dispatch label (`status-05:plan-ready`), first seen before the implement build ended, read after
  → M3 `build #<n> ended success, label still status-05:plan-ready`; `waiting` not called
- build ends on the label it started from: first-seen = `max(old first-seen, build end)` (= build end)
  → no M3 (None or waiting, not M3)
- pickup label, nothing queued → `waiting` result with reason `waiting: executors unknown`;
  with `waiting()` True → None
- `waiting=None` → no second evaluation, M1 / waiting kept
- follow-up / human label (`status-10:pr-created`, `status-07:code-review`) → None, `waiting` not called
- no `status_first_seen_at`, empty `shown`, or two shown labels → None
- running / unknown / unnamed (`#5`) builds are ignored by `_finished`; the newest finished build of a
  step wins

`tests/jenkins_tools/test_watch_issues.py` (mirrors `watch_issues.py`):
- `Entry.read_at` property: None without `last_read`, else `last_read.read_at`

## DATA

Returns `MismatchResult | None` (`kind` ∈ M1, M3, waiting in practice; `reason` text from F2).
