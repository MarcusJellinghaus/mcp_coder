# Step 6 — Jenkins cell contributor + Jenkins column

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` only. Write the tests first, then the code. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## WHERE

- New: `src/mcp_coder/hub/core/assess/jenkins_cell.py`
- New: `src/mcp_coder/hub/core/columns/jenkins.py`
- New: `tests/hub/core/assess/test_jenkins_cell.py`, `tests/hub/core/columns/test_jenkins.py`
- Modified: `src/mcp_coder/hub/core/assess/__init__.py` (insert `JenkinsCellContributor()`)
- Modified: `src/mcp_coder/hub/core/columns/__init__.py` (insert `JENKINS_COLUMN` after `STATUS_COLUMN`)
- Modified: `tests/hub/core/columns/test_basic.py::test_registry_lists_columns_by_order` (add `"jenkins"` between `"status"` and `"next_action"`)
- Modified: `tests/hub/core/assess/test_next_action.py::test_contributor_spec` (add `("jenkins_cell", 150)`)

## WHAT

```python
# assess/jenkins_cell.py
@dataclass(frozen=True)
class JenkinsCell:
    number: int
    status: str                 # BuildInfo.status
    url: str
    waiting: bool
    running_minutes: int | None # only while running
    step: str | None
    start: datetime
    duration_ms: int | None
    label: str                  # LABEL, else display name

JENKINS_CELL: CellKey[JenkinsCell] = CellKey("jenkins")

class JenkinsCellContributor:
    name = "jenkins_cell"
    order = 150
    def contribute(self, facts: RowFacts, ctx: AssessContext, draft: RowDraft) -> None: ...

# columns/jenkins.py
def jenkins_text(row: RowView) -> str: ...
def jenkins_background(row: RowView) -> str | None: ...
def jenkins_tooltip(row: RowView) -> str | None: ...
def jenkins_sort(row: RowView) -> tuple[int, int]: ...
JENKINS_COLUMN = ColumnSpec(id="jenkins", header="Jenkins", order=45, width=130,
    default_visible=True, parts=frozenset({JENKINS.name, EXECUTORS.name}),
    text=jenkins_text, sort_key=jenkins_sort, background=jenkins_background,
    tooltip=jenkins_tooltip, double_click="open_console")
```

## HOW

- Contributor reads `facts.get(JENKINS)` and `ctx.memory.get(facts.key).last_build`; step via `parse_build_name(build.label or build.display_name)`; waiting via `is_unnamed`.
- Column functions are pure functions of `RowView` reading `row.cells.get(JENKINS_CELL)`; `"open_console"` is the action id of step 7 (the UI only runs it when the action applies).
- Times in the tooltip in local time (`astimezone()`), as in `footer/basic.py`.

## ALGORITHM

```
fact = facts.get(JENKINS); build = fact.value.newest if fact and fact.value else None
if build is None: build = memory.last_build if memory else None
if build is None: return
running = build.status == "running"
minutes = int((ctx.now - build.timestamp).total_seconds() // 60) if running else None
draft.set_cell(JENKINS_CELL, JenkinsCell(..., waiting=running and is_unnamed(build.display_name, build.number), ...))
```

## DATA — column output

| Cell | text | background |
|---|---|---|
| none | `""` | `None` |
| running, waiting | `#412 · waiting` | `#fff3cd` |
| running | `#412 · 23 min` | `#cfe2ff` |
| `success` | `#411 ✓` | `#d1e7dd` |
| any other | `#411 ✗ failure` (status) | `#f8d7da` |

- Sort key: `(0, 0)` without a cell, else `(1, number)`.
- Tooltip lines: `step: implement`, `started: HH:MM`, `duration: N min` (or `running`), `result: failure`, `label: repo - #5 - implement`; `None` without a cell.

## Tests

- contributor: newest from `JENKINS` wins; falls back to `RowMemory.last_build` when no part; no build → no cell; running minutes from `ctx.now`; unnamed running build → `waiting=True`; step parsed from `LABEL`
- column: each table row above for text and background; tooltip lines; sort key; `parts` and `double_click` values
