# Step 2: Move the command-toolkit test helpers into `conftest.py`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
This is a test-only refactor: move the helpers, do not change their behaviour. The existing
tests in `tests/toolkits/command/test_toolkit_run.py` are the safety net and must pass
unchanged in what they assert. Run the project's checks; one commit for the whole step.

## WHERE

- Create `tests/toolkits/command/conftest.py`
- Modify `tests/toolkits/command/test_toolkit_run.py`

## WHAT

### `tests/toolkits/command/conftest.py`

Module docstring: shared helpers for the command toolkit tests. Moved verbatim from
`test_toolkit_run.py`:

```python
def _script(scripts: Path, name: str, body: str) -> None: ...
def _exit_script(scripts: Path, name: str, code: int, output: str = "") -> None: ...
def _writes_report(scripts: Path, xml: str, code: int) -> None: ...
```

`_writes_report` was a `@staticmethod` on `TestJunit`; it becomes a module-level function
with the same signature and body (writes `scripts/test.py`, which creates
`out/junit.xml` with `xml`, prints `runner output`, exits `code`). Keep its body as is.

### `tests/toolkits/command/test_toolkit_run.py`

- Delete `_script`, `_exit_script` and `TestJunit._writes_report`.
- Add `from .conftest import _exit_script, _script, _writes_report`
  (`__init__.py` exists in the folder; same pattern as `tests/cli/commands/verify/`).
- In `TestJunit`, replace `self._writes_report(` with `_writes_report(`.

## HOW

No fixtures added; `conftest.py` only holds plain helper functions. Nothing else imports
the helpers yet (step 3 does).

## ALGORITHM

None — code move.

## DATA

No new data structures.
