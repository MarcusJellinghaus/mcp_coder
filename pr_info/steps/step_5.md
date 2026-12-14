# Step 5 — `issue_timeline/render.py`: table rows and text

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_5.md`) only.
> Write the tests first, then the code. Make one commit with tests + code, all checks passing.

## WHERE

- `src/mcp_coder/services/issue_timeline/render.py`: new.
- `tests/services/issue_timeline/test_render.py`: new.

## WHAT

```python
COLUMNS = ("Start", "Duration", "Phase", "Who", "Details")
PHASE_OF_CATEGORY = {"bot_pickup": "waiting for coordinator",
                     "bot_busy": "bot working", "human_action": "waiting for human"}
NO_VALUE = "—"

Cells = tuple[str, str, str, str, str]

@dataclass(frozen=True)
class TableRow:
    cells: Cells
    tooltip: str               # plain text; full label names / console URL
    url: str | None            # console page of a build row
    children: tuple[TableRow, ...] = ()

def format_duration(delta: timedelta) -> str
def console_url(build: BuildInfo) -> str                    # moved unchanged
def row_cells(row: TimelineRow, now: datetime) -> Cells
def notes(timeline: IssueTimeline) -> list[str]
def table_rows(timeline: IssueTimeline) -> list[TableRow]
def timeline_text(timeline: IssueTimeline) -> str
```

`notes` is the one place that builds the note lines, used by `timeline_text` and by the hub dialog
(step 6):

```
lines = []
if github_error: lines += [f"GitHub: {github_error}"]
if jenkins_error: lines += [f"Jenkins: {jenkins_error}"]
elif jenkins_note: lines += [jenkins_note]
if no rows and no errors: lines += ["no history"]
return lines                      # never contains None or empty strings
```

`format_duration` (rounded down):

- under a minute: `"42 s"`
- under an hour: `"5 min"`
- under a day: `"2 h 5 min"`
- otherwise: `"3 d 4 h"`

Builds pass `timedelta(milliseconds=duration_ms)`.

`row_cells` (Start is always local `%Y-%m-%d %H:%M`):

- **Period:**
  - Duration: `format_duration(duration)`; current → `"… (as of HH:MM)"` with `now` in local
    time; `None` → `""`.
  - Phase: `PHASE_OF_CATEGORY.get(label_category(label), NO_VALUE)`.
  - Who:
    - coordinator → `"coordinator"`
    - bot → `f"bot · {step} #{number}"` when `bot_build` is set, else `"bot"`
    - human → `f"human · {actor}"` when there is an actor, else `"human"`
  - Details:
    - status change: `f"{from_label or NO_VALUE} → {label or NO_VALUE}"`
    - removal (`label is None`): `f"{from_label} removed"`
    - reopen: `f"issue reopened ({label or NO_VALUE})"`
    - duration `None` on a change while closed: add `" (issue closed)"`
- **StateChange** ("closed"): Duration and Phase empty; Who is the actor or `""`; Details is
  `"issue closed"`.
- **BuildEntry:** Duration is `format_duration(...)`, or `"running"` / `""` without a duration.
  Phase and Who are empty. Details is `f"{step} #{number}  {status}"`.

## ALGORITHM

`table_rows`:

```
for row in timeline.rows:
  children = tuple(build_row(b) for b in row.builds) if Period else ()
  tooltip = Details text + label names (Period) | console URL (BuildEntry) | Details (StateChange)
  url = console_url(build) for BuildEntry else None
```

`timeline_text`:

```
lines = [f"Issue timeline as of {local now}"]
+ notes(timeline)
+ one line per row: "  |  ".join(row_cells(...))
+ per child build: "    build: " + cells + "  " + console URL
return "\n".join(lines)
```

## HOW

Imports from `.timeline`: `IssueTimeline`, `Period`, `StateChange`, `BuildEntry`, `TimelineRow`,
`label_category`. No Qt and no `hub` imports.

## Tests (write first): `test_render.py`

- `format_duration`: 0 s, 59 s, 1 min, 62 min → `"1 h 2 min"`, 25 h → `"1 d 1 h"`.
- `console_url`: with and without a trailing slash (port from `test_history.py`).
- `row_cells`:
  - one case per row kind and role;
  - a current period shows "(as of HH:MM)" (computed with `astimezone()`, as the old `_local`
    helper did);
  - an unknown label gives Phase "—";
  - a running build shows "running".
- `notes` (parametrized): GitHub reason only; Jenkins reason (the note is not shown); Jenkins
  note only; both reasons; no rows and no errors → `["no history"]`; rows, no errors and
  `jenkins_note=None` → `[]`.
- `table_rows`: a busy period's builds become children with their console URL; a top-level build
  carries its URL; plain text only (no HTML escaping applied here).
- `timeline_text`: contains the `notes` lines, every row's Details and every build's console URL.
