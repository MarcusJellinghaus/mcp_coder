# Step 7 — `open_console` action

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_7.md` only. Write the tests first, then the code. Run pylint, pytest (fast unit tests, `-n auto`), mypy and lint-imports via the MCP tools until all pass, format, and make one commit.

## WHERE

- New: `src/mcp_coder/hub/core/actions/open_console.py`
- New: `tests/hub/core/actions/test_open_console.py`
- Modified: `src/mcp_coder/hub/core/actions/__init__.py` (append `OPEN_CONSOLE` to `ACTIONS`)

## WHAT

```python
def console_url(row: RowView | None) -> str | None:
    """`<build url>console` of the row's Jenkins cell; None without one."""

def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool: ...
def _open(ctx: ActionContext, row: RowView | None) -> ActionResult: ...

OPEN_CONSOLE = Action(id="open_console", label="Open Jenkins console", order=60,
                      scope="row", applies=_applies, run=_open)
```

## HOW

- `webbrowser.open` (stdlib) on the action worker; Qt-free, so no `UI_ACTIONS` handler is needed.
- Reads `row.cells.get(JENKINS_CELL)` from `..assess.jenkins_cell`.

## ALGORITHM

```
cell = row.cells.get(JENKINS_CELL) if row else None
url = (cell.url if cell.url.endswith("/") else cell.url + "/") + "console" if cell and cell.url else None
applies: url is not None
run: url None -> ActionResult(ok=False, message="no Jenkins build")
     opened = webbrowser.open(url); ActionResult(ok=opened, message="" if opened else f"could not open {url}")
```

## DATA

`ActionResult(ok, message)`; no refresh, no memory.

## Tests (monkeypatch `webbrowser.open`)

- applies only with a cell that has a url
- `console_url` appends `console` (with and without trailing slash)
- run opens the URL once and returns `ok=True`; `webbrowser.open` returning `False` → `ok=False` with message
