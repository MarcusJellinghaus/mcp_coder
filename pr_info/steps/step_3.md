# Step 3 — Launch warning says what setup will do

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) only.
Step 1 (`get_python_install_defaults` in `src/mcp_coder/utils/pyproject_config.py`) must exist;
if it does not, write one line to `pr_info/.blocked.txt` and stop.
Write the tests first, then the code. Commit once, with tests and implementation, when the
project's checks pass.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_launch.py` — `_warn_python_policy`.
- `tests/workflows/vscodeclaude/test_validate_target_repo.py`.

## WHAT

- Module constant `_NO_EXTRAS_WARNINGS: dict[ExtrasOutcome, str]` (one `%s` for the
  pyproject path), import `ExtrasOutcome` and `get_python_install_defaults` from
  `...utils.pyproject_config`.
- `_warn_python_policy(folder_path)` — same signature; the "declares no extras" warning text comes
  from the outcome.

## HOW

- Call `get_python_install_defaults(folder_path)` inside the existing `try` block, so an
  unreadable file is still reported once by the existing `except ValueError` branch.
- Still exactly one warning for the no-extras row.

## ALGORITHM

```
try:
    declared_extras = get_install_extras(...strict); defaults = get_python_install_defaults(folder_path); ...
except ValueError: (unchanged)
else:
    if declared_extras is None: logger.warning(_NO_EXTRAS_WARNINGS[defaults.extras_outcome], pyproject)
```

## DATA

```python
_NO_EXTRAS_WARNINGS = {
    "dev": "%s declares no [tool.mcp-coder.install] extras; setup installs the 'dev' extra",
    "none": "%s declares no [tool.mcp-coder.install] extras and defines no 'dev' extra; "
    "setup runs plain `uv sync`",
    "dev_fails": "%s declares no [tool.mcp-coder.install] extras and has no [project] table; "
    "setup will fail on `uv sync --extra dev`, so declare the extras",
}
```

## TESTS

- `tests/workflows/vscodeclaude/test_validate_target_repo.py` (`TestWarnOnlyRows`):
  - existing `test_no_extras_declared` (no `[project]`, tool settings only) → now asserts the
    plain `uv sync` text.
  - `[project]` with a `dev` extra, no declared extras → one warning naming `'dev'` extra install.
  - `[build-system]` only, no declared extras → one warning saying setup will fail and to declare
    the extras.
  - declared extras (`extras = ""`) → no extras warning (existing test stays green).
  - malformed TOML → still one warning naming the parse error (existing test stays green).
- Slow / integration tests: none.
