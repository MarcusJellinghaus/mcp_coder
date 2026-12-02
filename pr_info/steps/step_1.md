# Step 1: Free lines in `tools/jenkins_watch.py` (refactor only)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> This is a pure move refactor: no behaviour change and no new tests. Run pylint,
> mypy, pytest (fast unit tests, `-n auto`) and `check_file_size(max_lines=750)`.
> Format with `run_format_code`, then make exactly one commit.

## Why

`tools/jenkins_watch.py` is at exactly 750 lines, CI's hard limit. Step 3 adds about
10–15 lines. Moving three self-contained symbols frees about 35.

## WHERE

- `tools/jenkins_watch.py` — remove `Options`, `describe`, `list_line`; import them by name.
- `tools/jenkins_watch_output.py` — add them.

## WHAT

Move unchanged (same names, signatures, docstrings):

```python
@dataclass(frozen=True)
class Options: ...                      # job, pattern, limit, interval, idle, stall,
                                        # report, log_dir, watch_only, issue, since
def describe(build: BuildInfo) -> str: ...
def list_line(build: BuildInfo) -> str: ...
```

## HOW

- `tools/jenkins_watch_output.py`:
  - Add imports: `re`, `dataclass`, `from datetime import time as clock_time`
    (`Path` is already imported), and
    `from mcp_coder.utils.jenkins_operations import BuildInfo`.
  - Place the three symbols after `positive_float`.
  - Docstring: replace "Also holds positive_float(), the watcher's argparse type for
    its timings. Stdlib only, like the follower." with a sentence saying it also
    holds `positive_float()` (the argparse type for timings), `Options` and the build
    summary lines `describe()` / `list_line()`. Drop the "Stdlib only" claim.
- `tools/jenkins_watch.py`:
  - Replace the definitions with one import block in the sibling-import style:
    ```python
    from jenkins_watch_output import (  # type: ignore[import-not-found]  # pylint: disable=import-error
        Options,
        describe,
        list_line,
    )
    ```
    Keep `import jenkins_watch_output` (still used for `positive_float` and `tee_output`).
  - Remove imports that become unused: `dataclass`, `clock_time`, and `re` if nothing
    else uses it (ruff/pylint will tell). Keep `Path` (used in `main`).
- Tests use `jenkins_watch.Options` and `jenkins_watch.list_line`. These still resolve
  through the by-name import, so no test changes.

## ALGORITHM

None (move only).

## DATA

Unchanged.

## Checks

- All existing `tests/tools/test_jenkins_watch*.py` pass unchanged.
- `tools/jenkins_watch.py` is about 715 lines or fewer.
