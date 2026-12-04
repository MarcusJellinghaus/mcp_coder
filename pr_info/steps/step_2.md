# Step 2 — Templates use the constants; `MCP_TIMEOUT` export only in test-command templates; docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Do the render baseline (part A) **before** touching `command_templates.py`.
> Change only the files listed under WHERE. Run the checks listed at the end;
> all must pass. Produce exactly one commit.

## Precondition

`src/mcp_coder/cli/commands/coordinator/command_templates.py` must have no
uncommitted changes when the baseline is rendered (earlier steps do not touch
it, so `HEAD` holds the base-branch version). Check with
`mcp__mcp-workspace__git(command="diff", args=["HEAD", "--stat"], pathspec=["src/mcp_coder/cli/commands/coordinator/command_templates.py"])`.
If it shows changes, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/cli/commands/coordinator/command_templates.py`
- `tests/cli/commands/coordinator/test_command_templates.py`
- `tests/cli/commands/coordinator/test_command_templates_setup.py`
- `docs/environments/environments.md` (env var table, rows `DISABLE_AUTOUPDATER` and `MCP_TIMEOUT`)
- Temporary: `.scratch/test_probe_issue299_render.py`, `.scratch/issue299_render/` (deleted at the end of this step, never committed)

## A — Render baseline (before editing)

Create `.scratch/test_probe_issue299_render.py`:

```python
"""Render probe for issue #299: compares all 16 templates against a baseline."""
import re
from pathlib import Path

from mcp_coder.cli.commands.coordinator.command_templates import (
    TEST_COMMAND_TEMPLATES,
    WORKFLOW_TEMPLATES,
)

BASE = Path(__file__).parent / "issue299_render"
KWARGS = {"log_level": "info", "issue_number": 123, "branch_name": "feat-x"}
TIMEOUT_LINE = re.compile(r"^(export|set) MCP_TIMEOUT=.*\n", re.MULTILINE)


def _renders() -> dict[str, str]:
    out = {f"test_{k}": v.format(**KWARGS) for k, v in TEST_COMMAND_TEMPLATES.items()}
    for name, (linux, windows) in WORKFLOW_TEMPLATES.items():
        out[f"wf_{name}_linux"] = linux.format(**KWARGS)
        out[f"wf_{name}_windows"] = windows.format(**KWARGS)
    return out


def test_render() -> None:
    renders = _renders()
    assert len(renders) == 16
    if not BASE.exists():  # first run: write the baseline
        BASE.mkdir()
        for name, text in renders.items():
            (BASE / f"{name}.txt").write_bytes(text.encode("utf-8"))
        return
    for name, text in renders.items():
        expected = (BASE / f"{name}.txt").read_bytes().decode("utf-8")
        if name.startswith("wf_"):
            expected = TIMEOUT_LINE.sub("", expected)
        assert text == expected, name
```

Run it once:
`mcp__mcp-tools-py__run_pytest_check(extra_args=["-p", "no:cacheprovider", ".scratch/test_probe_issue299_render.py"])`
→ writes 16 files to `.scratch/issue299_render/`.

## B — Tests first (TDD)

`tests/cli/commands/coordinator/test_command_templates.py`:
- Import `MCP_TIMEOUT_MS` from `mcp_coder.llm.claude_settings`, and
  `TEST_COMMAND_TEMPLATES` and `WORKFLOW_TEMPLATES` from
  `mcp_coder.cli.commands.coordinator` (the package re-exports both).
- In `TestFixConflictTemplateLlmArgs`, replace
  `test_templates_pass_mcp_config_and_timeout` with:

```python
def test_only_test_commands_export_mcp_timeout(self) -> None:
    """Only the test-command templates export MCP_TIMEOUT.

    Fix-conflict templates still pass --mcp-config; no workflow template sets
    MCP_TIMEOUT, so prepare_llm_environment supplies it for their LLM runs.
    """
    export = f"MCP_TIMEOUT={MCP_TIMEOUT_MS}"
    for template in (FIX_CONFLICT_COMMAND_TEMPLATE, FIX_CONFLICT_COMMAND_WINDOWS):
        assert "fix-conflict" in template
        assert "--mcp-config .mcp.json" in template
    for linux, windows in WORKFLOW_TEMPLATES.values():
        assert "MCP_TIMEOUT" not in linux
        assert "MCP_TIMEOUT" not in windows
    for template in TEST_COMMAND_TEMPLATES.values():
        assert export in template
```

`tests/cli/commands/coordinator/test_command_templates_setup.py`:
- Import `DISABLE_AUTOUPDATER_DEFAULT` from `mcp_coder.llm.claude_settings`.
- In `test_windows_workflow_prints_tool_versions`, replace the anchor:

```python
autoupdater_index = lines.index(f"set DISABLE_AUTOUPDATER={DISABLE_AUTOUPDATER_DEFAULT}")
for line in WIN_VERSION_LINES:
    assert autoupdater_index < lines.index(line) < command_index
```

Run these two test files: the fix-conflict test now fails (export still
present) — expected before part C.

## C — Implementation

WHERE: `command_templates.py`. HOW:
`from mcp_coder.llm.claude_settings import DISABLE_AUTOUPDATER_DEFAULT, MCP_TIMEOUT_MS`

Change only the export lines; every other template line stays byte-identical.

| Template | Technique | `DISABLE_AUTOUPDATER` | `MCP_TIMEOUT` |
|---|---|---|---|
| `DEFAULT_TEST_COMMAND` | split the `"""…"""` at the two export lines, concatenate an f-string for them | `export DISABLE_AUTOUPDATER={DISABLE_AUTOUPDATER_DEFAULT}` | `export MCP_TIMEOUT={MCP_TIMEOUT_MS}` (kept) |
| `DEFAULT_TEST_COMMAND_WINDOWS` | split the `r"""…"""` the same way; both remaining parts stay raw strings | `set DISABLE_AUTOUPDATER={DISABLE_AUTOUPDATER_DEFAULT}` | `set MCP_TIMEOUT={MCP_TIMEOUT_MS}` (kept) |
| `_linux_setup_template` | already concatenated | `f"export DISABLE_AUTOUPDATER={DISABLE_AUTOUPDATER_DEFAULT}\n"` | delete `"export MCP_TIMEOUT=30000\n"` |
| `CREATE_PR_COMMAND_TEMPLATE` | split the `"""…"""` at the export line, concatenate an f-string | `export DISABLE_AUTOUPDATER={DISABLE_AUTOUPDATER_DEFAULT}` | delete the line |
| `_windows_template` | already `rf"""` | `set DISABLE_AUTOUPDATER={DISABLE_AUTOUPDATER_DEFAULT}` | delete the line; the blank line before `echo tool versions` stays |

Example shape (`DEFAULT_TEST_COMMAND`):

```python
DEFAULT_TEST_COMMAND: str = (
    """# Tool verification
...
mcp-coder verify
"""
    f"export DISABLE_AUTOUPDATER={DISABLE_AUTOUPDATER_DEFAULT}\n"
    f"export MCP_TIMEOUT={MCP_TIMEOUT_MS}\n"
    """# Environment setup
...
"""
)
```

Do not put `{log_level}`, `{issue_number}` or `{branch_name}` inside a new
f-string part — keep them in the unchanged plain/raw parts, so no brace
doubling is needed.

Add one Python comment above `DEFAULT_TEST_COMMAND` (not inside any script):
only the test-command scripts call `claude` with MCP servers directly
(`mcp list`, `-p`), so only they export `MCP_TIMEOUT`; every LLM run mcp-coder
launches gets it from `prepare_llm_environment` (`llm/env.py`), where a value
already set on the agent wins.

## ALGORITHM

None beyond the probe in part A (render 16 templates → compare to baseline
with the `MCP_TIMEOUT` line removed from the 14 workflow renders).

## DATA

Template constants stay `str`; `TEST_COMMAND_TEMPLATES` and `WORKFLOW_TEMPLATES`
keep their shapes and keys.

## D — Verify and clean up

1. Run the probe again — must pass (test-command renders identical; workflow
   renders differ only by the removed `MCP_TIMEOUT` line).
2. Delete `.scratch/test_probe_issue299_render.py` (`delete_this_file`) and
   `.scratch/issue299_render/` (`delete_directory(..., recursive=True)`).

## E — Docs: `docs/environments/environments.md`

Change only the "Set by" column (4th column) of two rows in the env var table:

- `DISABLE_AUTOUPDATER`:
  `` `llm/env.py` (default `DISABLE_AUTOUPDATER_DEFAULT` from `llm/claude_settings.py`), `command_templates.py`, batch launchers ``
- `MCP_TIMEOUT`:
  `` `llm/env.py` (default `MCP_TIMEOUT_MS` from `llm/claude_settings.py`), the test-command templates in `command_templates.py`, `vscodeclaude/session_setup.py`, batch launchers ``

## F — Acceptance greps

Use `mcp__mcp-workspace__search_files` with `glob="src/**/*.py"`:

1. `pattern="30000"` → exactly one match, in `src/mcp_coder/llm/claude_settings.py`.
2. `pattern="DISABLE_AUTOUPDATER=1"` → no match.
3. `pattern="\"DISABLE_AUTOUPDATER\", \"1\""` → no match.
4. `pattern="DISABLE_AUTOUPDATER_DEFAULT\s*(:\s*str\s*)?="` → exactly one match, in `claude_settings.py`.

If any grep fails, write one line to `pr_info/.blocked.txt` naming the failing
grep and stop.

## Checks

- `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "tests/cli/commands/coordinator"])`
- Fast unit test suite, pylint, mypy, `run_tach_check`, `run_lint_imports_check`
- `run_format_code`, then commit (paths: the four files under WHERE, not `.scratch/`):
  `refactor(coordinator): take Claude env defaults from claude_settings; export MCP_TIMEOUT only in test commands`
