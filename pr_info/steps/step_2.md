# Step 2 — Move the log parsing into `tools/jenkins_watch_labels.py`

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`). Implement only
> this step: move the tests first, add the new tests, then move the code and change
> `inspect_log`. Behaviour of the watcher stays the same. Run pylint, pytest (fast unit
> tests) and mypy as described in `.claude/CLAUDE.md`; all must pass. Format, then make one
> commit.

## WHERE

- Create `tools/jenkins_watch_labels.py`
- Create `tests/tools/test_jenkins_watch_labels.py`
- Modify `tools/jenkins_watch.py`, `tests/tools/test_jenkins_watch.py`

## WHAT

Move unchanged from `jenkins_watch.py` to `jenkins_watch_labels.py`:
`MAX_PRINTED_MATCHES`, `MAX_WARNING_WIDTH`, `_TS`, `IGNORED`, `SECTION_START`,
`SECTION_END`, `BUILD_NAME`, `LABEL_CHANGE`, `LOG_PATTERNS`, `LogMatch`, `log_filename`,
`command_section`, `scan_log`, `label_change`, `inspect_log`.

New / changed in the helper:

```python
def new_label(change: str) -> str:
    """Return the label a change ends on: the part after " → ", or the bare label."""
    return change.split(" → ")[-1]


def inspect_log(client, job_path, number, log_dir, display_name="", saved_at=None
) -> tuple[bool, str | None]:
    """... Returns: (saved, label): saved is False if the log could not be downloaded or
    saved; label is the label the last label change ends on, None without one."""
```

`inspect_log` prints exactly as before (`  label: <old → new>`), and returns
`(False, None)` on a failed download, `(True, new_label(change) if change else None)`
otherwise.

Helper module docstring: one paragraph — "Log scanning, the label rule from labels.json and
the GitHub issue read for tools/jenkins_watch.py." (later steps fill in the rest).

## HOW

In `jenkins_watch.py`:

```python
# Sibling script in tools/; resolved at runtime via sys.path[0].
from jenkins_watch_labels import (  # type: ignore[import-not-found]  # pylint: disable=import-error
    inspect_log,
)
```

- The watcher's nested `inspect(build)` returns the label:
  `saved_label: tuple[bool, str | None] = inspect_log(...)`; `return saved_label[1]`
  (annotated local: sibling results are `Any`, mypy `no-any-return`). Callers ignore it
  for now.
- `--inspect` in `main`: `saved = [inspect_log(...)[0] for number in args.inspect]`;
  exit 3 when any is False (unchanged behaviour).
- Remove imports the watcher no longer needs.

## Tests

- Move to `tests/tools/test_jenkins_watch_labels.py` (import the helper with
  `importlib.import_module("jenkins_watch_labels")` after putting `tools/` on `sys.path`,
  as `test_jenkins_watch.py` does): every test of `scan_log`, `command_section`,
  `label_change`, `log_filename`, `inspect_log` (direct calls), the handoff/Text Finder/
  Timestamper tests, and their constants (`EXECUTOR_LOG`, `SAVED_AT`, `LONG_ERROR`,
  `LONG_WARNING`, `TIMESTAMPS`, `INFO_LINE`, a copy of `FAILING_LOG`).
- Keep in `test_jenkins_watch.py`: watch loop, `changed_builds`, `issue_pattern`,
  `list_line`, all `main(...)` tests (`--inspect`, `--list`, exit codes).
- New tests in the helper test file:
  - `new_label("status-06:implementing → status-07:code-review") == "status-07:code-review"`;
    `new_label("status-06f:implementing-failed") == "status-06f:implementing-failed"`
  - `inspect_log` on a log ending on a label change returns `(True, "status-07:code-review")`
  - `inspect_log` with `get_console_output` raising `JenkinsError` returns `(False, None)`

## DATA

`inspect_log` → `tuple[bool, str | None]`.
