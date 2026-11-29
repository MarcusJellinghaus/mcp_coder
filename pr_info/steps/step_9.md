# Step 9: `implement` — check-loop lines

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md`.
Tests first, then `workflows/implement/check_loop.py`. Run the checks listed in
the summary; one commit.

## WHERE

- `src/mcp_coder/workflows/implement/check_loop.py`
- Tests: extend `tests/workflows/implement/test_output_lines.py` (or a new
  `tests/workflows/implement/test_check_loop_levels.py`)

## WHAT

```python
def _run_group(
    loaded: LoadedToolkit, project_dir: Path, requests: list[str], level: int
) -> str | None: ...
```

`check_and_fix` signature unchanged.

## HOW

- In `check_and_fix`: `level = OUTPUT if entry == "implement_final" else logging.INFO`.
- `_run_group` logs both the `<request> skipped: …` line and the
  `<request>: <status> (<s> s): <summary>` line at `level`.
- `"%s skipped: no check or test requests to run", entry` → `logger.log(level, …)`
  (so `implement_final skipped: …` is at OUTPUT).
- `Checks passed after %d fix turns`: not logged when `turn == 0`; when
  `turn > 0` logged at OUTPUT (both entries).
- Everything else unchanged (`Running checks...`, `Applied fixes from LLM …`).

## ALGORITHM

```
level = OUTPUT if entry == "implement_final" else INFO
text = _run_group(..., checks, level) / _run_group(..., tests, level)
if text is None:
    if turn: log OUTPUT "Checks passed after {turn} fix turns"
    return clean
```

## DATA

Unchanged.

## Tests

Mock `load_toolkit` / `run_request` / `_fix_turn` as the existing
`check_loop` tests do.

- `entry="implement_final"`, all ok → summary lines at OUTPUT, no
  `Checks passed` record.
- `entry="implement_task"`, all ok → summary lines at INFO.
- One finding, one fix turn, then ok → `Checks passed after 1 fix turns` at OUTPUT.
- Empty binding for `implement_final` → `implement_final skipped: …` at OUTPUT;
  for `implement_task` at INFO.
- A `skipped` request result in `implement_final` → its line at OUTPUT.

Update existing tests asserting `Checks passed after 0 fix turns`.
