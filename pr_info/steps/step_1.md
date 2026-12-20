# Step 1 — Print toolkit VerifyItem hints in `mcp-coder verify`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_1.md`) only. Write the test first, then the code.
> Keep the change minimal. Make one commit containing tests, code and the doc
> change, with all project checks passing.

## WHERE

- `src/mcp_coder/cli/commands/verify/project_toolkit.py`
- `tests/cli/commands/verify/test_project_toolkit.py`
- `docs/architecture/toolkit-interface.md` (§ Verify)

## WHAT

New private helper in `project_toolkit.py`:

```python
def _item_rows(
    item: VerifyItem, status: str, symbols: dict[str, str], indent: int
) -> list[Row]:
    """Return the item's row, followed by its hint row when it has a hint."""
```

- `status`: the status to show; `_group_rows` passes the downgraded one
  (`error` → `warning`).
- Use it in `_shared_rows` (with `item.status`, `indent + 2`) and in
  `_group_rows` (with the possibly downgraded `status`, `indent + 4`), in place
  of the `Row(...)` built inline there today.

## HOW

- Import `hint_row` next to `Row, SectionBuilder` from `....utils.verify_render`.
- `_shared_rows` → `rows.extend(_item_rows(...))`; `_group_rows` →
  `group.extend(_item_rows(...))`. Return types stay `list[Row]`
  (`hint_row` returns a `Row`).
- `_key()` stays `(name, status, message)`: the hint does not affect sharing.
- Update the docstring of `toolkit_rows` to say that each item's hint is shown
  under its row.

## ALGORITHM

```
row = Row(item.name, symbols[_VERIFY_STATUS_SYMBOL[status]],
          item.message or item.status, indent)
rows = [row]
if item.hint:
    rows.append(hint_row(f"-> {item.hint}"))
return rows
```

`item.message or item.status` keeps today's fallback text (the original status).

## DATA

- `_item_rows` → `list[Row]` of length 1 or 2.
- `toolkit_rows`'s result is unchanged: hint rows have marker `""`, so they never count as `[ERR]`.

## Tests (write first) — `tests/cli/commands/verify/test_project_toolkit.py`

Add one test using the existing `run` fixture (fake toolkit, default bindings,
so `format`, `check` and `test` are all verified):

```python
def test_hints_shown_under_their_rows(run: Callable[..., _Run]) -> None:
    shared = VerifyItem("environment", "ok", "", hint="use the venv")
    result = run(verify={
        "format": [shared],
        "check": [shared,
                  VerifyItem("ruff", "warning", "stale", hint="update ruff"),
                  VerifyItem("mypy", "ok")],
        "test": [shared],
    })
    # line after each row: lines[lines.index(result.row(label)) + 1].strip()
    # environment (shared) -> "-> use the venv"
    # ruff (grouped)       -> "-> update ruff"
    # mypy (no hint)       -> next line does not start with "->"
    # result.ok is True
```

The existing tests stay as they are; none of their items has a hint.

## Doc — `docs/architecture/toolkit-interface.md`

In § Verify, replace "- `hint` is not shown. The pre-flight ignores warnings." with:
"- `mcp-coder verify` shows `hint` as a `->` line under the item's row. The
pre-flight ignores warnings and hints."
