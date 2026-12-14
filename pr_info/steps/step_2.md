# Step 2 — `issue_timeline/timeline.py` part 1: model, event parsing, pairing

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
> Write the tests first, then the code. Make one commit with tests + code, all checks passing.
> `src/mcp_coder/hub/core/history.py` stays untouched in this step; it is deleted in step 6.

## WHERE

- `src/mcp_coder/services/issue_timeline/__init__.py`: package docstring only (no re-exports).
- `src/mcp_coder/services/issue_timeline/timeline.py`: new.
- `tests/services/issue_timeline/__init__.py`: empty.
- `tests/services/issue_timeline/test_timeline.py`: new (the one test file of `timeline.py`;
  step 3 adds to it).

## WHAT

Module docstring: a pure module (no I/O, no `hub`, no Qt) holding the timeline model and its rules.

Constants and types, copied from `hub/core/history.py` unless noted:

```python
STATUS_PREFIX = "status-"
STATUS_PAIR_WINDOW_SECONDS = 5

@dataclass(frozen=True)
class StatusChange:      # at, from_label, to_label, actor — unchanged
@dataclass(frozen=True)
class StateChange:       # at, event ("closed" / "reopened"), actor — unchanged
@dataclass(frozen=True)
class BuildEntry:        # build: BuildInfo, step: str — unchanged
```

`Period` / `TimelineRow` follow in step 3 and `IssueTimeline` in step 4, each with its first user.

Functions:

```python
def parse_event_time(created_at: str) -> datetime | None          # moved unchanged
def _pair_status_events(timed) -> list[StatusChange]               # moved unchanged (+ _status_events)
def changes_from_events(events: Sequence[EventData]) -> list[StatusChange | StateChange]
```

## ALGORITHM (`changes_from_events`)

```
timed = [(parse_event_time(e.created_at), e) for e in events if the time parses]
sort timed canonically by (at, event, label or "", actor or "")   # as build_history today
changes = _pair_status_events(timed) + [StateChange(at, e.event, e.actor) for closed/reopened]
return sorted(changes, key=lambda c: (c.at, isinstance(c, StatusChange)))  # state first at equal time
```

## HOW

- Imports: `mcp_coder.mcp_workspace_github` (`EventData`) and
  `mcp_coder.jenkins_operations.models.BuildInfo`. Both are lower layers, so no tach change.

## Tests (write first): `test_timeline.py`

Port from `tests/hub/core/test_history.py`, retargeted to `changes_from_events`:

- `test_parse_event_time` (same table).
- The pairing cases: within the window, outside the window, unpaired labeled / unlabeled,
  non-status labels dropped, closed / reopened, empty or malformed times skipped.
- Order independence at equal time; same-actor pairs preferred; the paired actor falls back to the
  unlabel actor.

New:

- A `closed` and a status change at the same time come out with the `StateChange` first.
