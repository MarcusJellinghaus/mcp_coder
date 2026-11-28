# Step 2: Shared PATH overlay helper (refactor)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_2.md`) only. Write the tests first, then the code. This
is a pure refactor: existing tests in `tests/install/test_project_setup.py` and
`tests/cli/commands/test_verify_setup.py` must pass unchanged. Run pylint, mypy
and the fast pytest selection, format, and commit once.

## WHERE

- `src/mcp_coder/utils/executable.py` — new function
- `src/mcp_coder/install/project_setup.py` — `run_setup` uses it
- `src/mcp_coder/cli/commands/verify_setup.py` — `setup_rows` uses it
- `tests/utils/test_executable.py` — new test class next to the
  `venv_search_path` tests

## WHAT

```python
def setup_env_overlay(project_dir: Path, after_python: bool) -> dict[str, str]:
    """Environment entries for a setup step; {} before any ``python`` step."""
```

## HOW

- `run_setup` loop:

```
after_python = False
for step in steps:
    if step.builtin is not None:
        _BUILTINS[step.builtin](project_dir, refresh, skip_overrides)
        after_python = after_python or step.builtin == "python"
    else:
        _run_argv_step(step, project_dir, setup_env_overlay(project_dir, after_python))
```

- `setup_rows`: `path = setup_env_overlay(project_dir, after_python).get("PATH")`;
  drop the direct `venv_search_path` import if unused.

## ALGORITHM

```
if not after_python: return {}
return {"PATH": venv_search_path(project_dir), "VIRTUAL_ENV": str(project_dir / ".venv")}
```

## DATA

`dict[str, str]`, empty or with keys `PATH` and `VIRTUAL_ENV`.

## Tests (write first)

- `setup_env_overlay(p, False) == {}`.
- `setup_env_overlay(p, True)`: `PATH` starts with `get_bin_dir(p / ".venv")`
  followed by `os.pathsep`; `VIRTUAL_ENV == str(p / ".venv")`.
