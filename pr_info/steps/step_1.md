# Step 1 — vscodeclaude: no issue number after `/check_branch_status`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`.
> Follow TDD: add the two tests first, see them fail, then change
> `session_setup.py`. Run format, pylint, mypy and the fast unit tests; all must pass.
> Produce exactly one commit for this step.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_setup.py`
- `tests/workflows/vscodeclaude/test_session_setup_flow.py`

## WHAT

```python
# Commands whose skill takes the issue number as an explicit target. The session
# checks the checked-out branch, so no number is appended to these.
_COMMANDS_WITHOUT_ISSUE: frozenset[str] = frozenset({"/check_branch_status"})


def _first_prompt(command: str, issue_number: int | None) -> str:
    """Return the first prompt of a session: ``"<cmd> <issue>"``, or the bare
    command for commands in ``_COMMANDS_WITHOUT_ISSUE``."""
```

## HOW

- Place the constant and `_first_prompt` above `build_step_argv`.
- `build_step_argv`: replace
  `prompt = f"{command} {issue_number}" if session_id is None else command`
  with `prompt = _first_prompt(command, issue_number) if session_id is None else command`.
- `orchestrate`, single-command branch: replace
  `prompt = f"{cmds[0]} {spec.issue_number}"` with
  `prompt = _first_prompt(cmds[0], spec.issue_number)`.
- Docstrings:
  - `build_step_argv`: the summary sentence promising ``"<cmd> <issue>"`` and the
    `issue_number` Args line say the number is appended except for commands in
    `_COMMANDS_WITHOUT_ISSUE`.
  - `orchestrate`: the "1 command → one interactive ``claude``" part says the prompt is
    built by `_first_prompt`.
- Exact string match only (labels in `src/mcp_coder/config/labels.json` are exactly
  `"/check_branch_status"`). No `labels.json` change.

## ALGORITHM

```
def _first_prompt(command, issue_number):
    if command in _COMMANDS_WITHOUT_ISSUE:
        return command
    return f"{command} {issue_number}"
```

## DATA

- `_first_prompt` returns `str`.
- `build_step_argv` / `orchestrate` signatures and return types unchanged.

## Tests (write first)

In `tests/workflows/vscodeclaude/test_session_setup_flow.py`, class
`TestOrchestrateCommandShapes`, using the existing `fake_run` fixture, `_make_spec`,
`_is_claude`, `_is_prompt`:

1. `test_one_command_check_branch_status_has_no_issue`:
   `orchestrate(_make_spec(commands=["/check_branch_status"]), Path("/proj"), {})` →
   one call, `_is_claude(argv)`, `argv[-1] == "/check_branch_status"`.
2. `test_multi_command_first_check_branch_status_has_no_issue`:
   commands `["/check_branch_status", "mcp-coder verify", "mcp-coder commit"]` →
   first argv is a prompt with `"--output-format"`, contains `"/check_branch_status"`
   and not `"/check_branch_status 123"`.

Existing assertions (`"mcp-coder implement 123"`) cover "other first commands unchanged";
do not modify them.

## Checks

- `run_format_code`, `run_pylint_check`, `run_mypy_check`,
  `run_pytest_check` with `["-n", "auto", "-m", "<fast unit marker expression from CLAUDE.md>"]`.
