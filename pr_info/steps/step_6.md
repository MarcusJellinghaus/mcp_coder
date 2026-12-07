# Step 6 — `open_pr` row action

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> Step 4 must be done (`PR_CELL`, `PrCell` in `hub/core/assess/pr_cell.py`);
> if not, write one line to `pr_info/.blocked.txt` and stop. TDD: write
> `tests/hub/core/actions/test_open_pr.py` first; monkeypatch
> `webbrowser.open` (never open a real browser). Run pylint, mypy, ruff,
> lint-imports, tach, vulture and the fast pytest run; all must pass. Format
> with `run_format_code`. One commit: "feat(hub): add open_pr action".

## WHERE

- new `src/mcp_coder/hub/core/actions/open_pr.py`
- `src/mcp_coder/hub/core/actions/__init__.py` (register)
- new `tests/hub/core/actions/test_open_pr.py`

## WHAT

```python
def _pr_url(row: RowView | None) -> str | None:
    """Return PR_CELL.url when the row's PR cell has a number, else None."""

def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool: ...
def _open(ctx: ActionContext, row: RowView | None) -> ActionResult: ...

OPEN_PR = Action(id="open_pr", label="Open PR", order=100, scope="row",
                 applies=_applies, run=_open)          # no busy_label, not inline
```

## HOW

- `import webbrowser` at module level (tests patch `open_pr.webbrowser.open`).
- Runs on the action pool like every action (engine unchanged).
- Register: `ACTIONS = [REFRESH, FULL_REFRESH, REPOS, OPEN_CONFIG, RUN_VERIFY, OPEN_PR]`.

## ALGORITHM

```
url = _pr_url(row)
if url is None: return ActionResult(ok=False, message="no PR")
if not webbrowser.open(url): return ActionResult(ok=False, message=f"could not open {url}")
return ActionResult(ok=True)
```

## DATA

- `ActionResult(ok=True)` or `ActionResult(ok=False, message=...)`.

## Tests (`tests/hub/core/actions/test_open_pr.py`)

- `applies`: row with `PrCell(number=518, url=...)` → True; cell without
  number ("CI failing" / "merged") → False; no cell → False; `row=None` → False.
- `run`: `webbrowser.open` patched to record and return True → called once
  with the url, `ok=True`; returning False → `ok=False`.
- `OPEN_PR` has `scope == "row"`, `busy_label is None`, `inline is False`,
  and is in `ACTIONS`.
