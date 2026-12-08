# Step 1 — Pure core `hub/core/history.py`: entries, `build_history`, formatter

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_1.md`) only. TDD: write the table-driven tests in
`tests/hub/core/test_history.py` first, then the module. No network, no Qt.
Update the three docs listed below. Run pylint, the fast pytest set
(`-n auto`), mypy and lint-imports; all must pass. Format the code and make
exactly one commit.

## WHERE

- Create `src/mcp_coder/hub/core/history.py` (pure part only in this step).
- Create `tests/hub/core/test_history.py`.
- Docs: `docs/hub/data-model.md` §4.13, `docs/hub/requirements.md` R-10,
  `docs/hub/open-decisions.md` D-03.

## HOW (imports)

- `from mcp_coder.mcp_workspace_github import EventData`
- `from mcp_coder.jenkins_operations.models import BuildInfo`
- Do **not** import `mcp_coder.jenkins_tools` (contract `hub_no_jenkins_tools`)
  nor `..engine_actions` (import cycle once step 3 registers the action).

## WHAT

```python
STATUS_PAIR_WINDOW_SECONDS = 5
STATUS_PREFIX = "status-"

@dataclass(frozen=True)
class StatusChange:
    at: datetime            # aware UTC
    from_label: str | None  # None = "—"
    to_label: str | None
    actor: str | None

@dataclass(frozen=True)
class StateChange:
    at: datetime
    event: str              # "closed" | "reopened"
    actor: str | None

@dataclass(frozen=True)
class BuildEntry:
    build: BuildInfo        # build.timestamp is already aware UTC
    step: str

HistoryEntry = StatusChange | StateChange | BuildEntry

def parse_event_time(created_at: str) -> datetime | None: ...
def build_history(label_events: Sequence[EventData], builds: Sequence[BuildEntry]) -> list[HistoryEntry]: ...
def entry_time(entry: HistoryEntry) -> datetime: ...
def console_url(build: BuildInfo) -> str: ...
def format_duration(ms: int) -> str: ...
def entry_text(entry: HistoryEntry) -> str: ...
```

## ALGORITHM

`parse_event_time`: `datetime.fromisoformat(s)`; `ValueError` (incl. `""`) →
`None`; naive → `replace(tzinfo=UTC)`, aware → `astimezone(UTC)`.

`build_history`:
```
timed = [(parse_event_time(e["created_at"]), e) for e in label_events]; drop at=None
sort timed by (at, event, label or "", actor or "")      # canonical → order-independent
states = StateChange for event in ("closed", "reopened")
offs / ons = "unlabeled" / "labeled" events whose label startswith "status-"
cands = sorted((off.actor != on.actor, |on.at - off.at|, i, j) for i,off, j,on if gap <= 5 s)
greedy over cands: unused i and j → StatusChange(on.at, off.label, on.label, on.actor or off.actor)
leftover off → StatusChange(at, label, None, actor); leftover on → StatusChange(at, None, label, actor)
builds sorted by (timestamp, number); return sorted(changes + states + builds,
    key=lambda e: (entry_time(e), isinstance(e, BuildEntry)))   # stable sort
```

`console_url`: `build.url` + `/` if missing + `console`.

`format_duration(ms)`: `< 60 s` → `"{s} s"`, else `"{ms // 60000} min"`.

`entry_text` (time = `entry_time(e).astimezone()` as `%Y-%m-%d %H:%M`, i.e. local):
- `StatusChange`: `"{time}  {from or '—'} → {to or '—'}"` + `"  by {actor}"` when set.
- `StateChange`: `"{time}  issue {event}"` + `"  by {actor}"` when set.
- `BuildEntry`: `"{time}  {step} #{number}  running"` when `status == "running"`,
  else `"{time}  {step} #{number}  {format_duration(ms)}  {status}"` (duration
  part omitted when `duration_ms is None`).

## DATA

`build_history` returns a `list[HistoryEntry]` sorted by time; at equal
timestamps a status / state change sorts before a build.

## Tests (table-driven, `tests/hub/core/test_history.py`)

Helpers: `_event(event, label, created_at, actor)` → `EventData` dict;
`_build(number, ts, status="success", duration_ms=60000, url=...)` → `BuildInfo`.

- unlabeled + labeled 3 s apart → one `from → to` with the labeled actor.
- 6 s apart → two unpaired entries (`X → —`, `— → Y`).
- equal timestamps: result identical for input order A,B and B,A.
- two candidate pairs at equal time, different actors → same-actor pairs win.
- unpaired labeled → `— → X`; unpaired unlabeled → `X → —`.
- non-status labels dropped; old names (e.g. `status-03f:old-name`) kept by prefix.
- closed / reopened → `StateChange` with actor.
- events only (no builds); builds only (no events); both empty → `[]`.
- ordering: interleaved by time; status change before build at equal time.
- timezone: `created_at` with `+02:00` offset compares correctly against a UTC
  build timestamp; result `at` is UTC.
- empty and malformed `created_at` → event skipped, no exception.
- `entry_text`: each kind, actor `None`, running build, `duration_ms=None`;
  expected time built with `at.astimezone()` so the test is TZ-independent.
- `console_url` with and without a trailing `/`.

## Docs

- `data-model.md` §4.13: `HistoryEntry = StatusChange(at, from_label,
  to_label, actor) | StateChange(at, event, actor) | BuildEntry(BuildInfo,
  step)`; `StateChange` = closed / reopened; events without a time are skipped.
- `requirements.md` R-10 and `open-decisions.md` D-03: remove "(and F10's
  history view)" — folder / git / VS Code state is shown in the Next Action
  tooltip only.
