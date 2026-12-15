# Step 6 — Move the setup diagnosis to `install/setup_state.diagnose_setup`

Read `pr_info/steps/summary.md` first (design change 4). The setup check runs subprocesses (`check` commands)
and resolves executables; that part leaves the CLI so `setup_rows` only renders and its tests patch names
outside the verify package.

## LLM prompt

> Implement step 6 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_6.md`.
> Move `_static_problems` and `_setup_state` from `src/mcp_coder/cli/commands/verify_setup.py` into
> `src/mcp_coder/install/setup_state.py`, add `diagnose_setup()` there, and make `setup_rows` call it.
> Output unchanged. Tests first for `diagnose_setup`. One commit.

## WHERE

- `src/mcp_coder/install/setup_state.py` — receives `_static_problems`, `_setup_state` (move_symbol), new `diagnose_setup`
- `src/mcp_coder/cli/commands/verify_setup.py` — `setup_rows` uses `diagnose_setup`
- `tests/install/test_setup_state.py` (or a new `tests/install/test_setup_state_diagnose.py` if the file would exceed
  750 lines) — `diagnose_setup` tests
- `tests/cli/commands/test_verify_setup.py` — `_MODULE = "mcp_coder.install.setup_state"` for `check_setup`,
  `resolve_executable`, `venv_python`

## WHAT

```python
SetupProblem = tuple[str, str]  # (status "ok"|"warning"|"error", message)

def diagnose_setup(
    project_dir: Path, config: SetupConfig
) -> tuple[list[SetupProblem], tuple[str, str | None, SetupProblem | None] | None]:
    """Static problems and, when the config has steps, the setup state from check_setup."""
```

## HOW

- `setup_state.py` already imports `resolve_executable`, `setup_env_overlay`, `venv_python`, `SetupConfig`; the moved
  functions need no new dependency. `SetupCheckError` and `check_setup` live in the same module.
- `verify_setup.py` imports `diagnose_setup` from `...install.setup_state`; drop its now-unused imports.

## ALGORITHM

```
diagnose_setup(project_dir, config):
    problems = _static_problems(project_dir, config)
    state = _setup_state(project_dir, config) if config.steps else None
    return problems, state

setup_rows: problems, state = diagnose_setup(...); rest of the summary/rows logic unchanged
```

## DATA

`(problems, state)` — `problems: list[(status, message)]`; `state: (status, text | None, problem | None) | None`.

## Tests (write first)

- `diagnose_setup` with no steps → `([...], None)`; with steps and `check_setup` patched to "current" →
  state `("ok", "current", None)`; `check_setup` raising `SetupCheckError` → problem tuple.
- `test_verify_setup.py` passes with retargeted patch strings only.
