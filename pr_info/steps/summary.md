# Summary — #1603: Launchers must fail when Claude settings `env` overrides VIRTUAL_ENV / MCP_CODER_* vars

## Problem

Claude Code applies the `env` block of its settings files on top of the environment it
inherits, and passes that env on to MCP servers and shells. A settings file that sets a
variable our launchers own (`VIRTUAL_ENV`, `MCP_CODER_VENV_PATH`, `MCP_CODER_VENV_DIR`,
`MCP_CODER_PROJECT_DIR`) silently replaces the launcher's value — e.g. mcp-tools-py then
runs pytest/mypy/pylint with the wrong interpreter. Nothing reports it.

## Goal

Every place that starts Claude scans the Claude settings sources first and **hard-stops**
when one of them sets a guarded variable in `env`. A malformed/unreadable settings file
is a warning, never a crash.

## Design / architectural changes

### 1. One pure scanner — `src/mcp_coder/llm/claude_settings.py`

The module (today: two env-var defaults) becomes the single home of the check.

- `GUARDED_ENV_VARS` — the four guarded names. `MCP_TIMEOUT` and `PATH` are deliberately
  not guarded.
- `MANAGED_SETTINGS_FILES: dict[str, Path]` — managed settings file per platform
  (`win32`, `darwin`, `linux`); a module constant so tests can patch it. Step 1 first
  checks the values against the Claude Code settings docs: the Windows path, any older
  Windows path Claude still reads (scanned too if so), and whether Claude reads a
  `managed-settings.d/` drop-in directory. The drop-in directory is globbed only if the
  docs confirm Claude reads it. The confirmed paths and the drop-in result go into the
  module docstring; no path ships unverified. Starting values to check: Windows
  `C:\Program Files\ClaudeCode\managed-settings.json`, macOS
  `/Library/Application Support/ClaudeCode/managed-settings.json`, Linux
  `/etc/claude-code/managed-settings.json`.
- `EnvOverride(NamedTuple)`: `file` (display path, home shown as `~`), `key`; property
  `message` → one line, file + key first, then "remove the key".
- `scan_claude_settings_env(cwd, *, settings_file, env, platform) -> (list[EnvOverride], list[str])`
  — errors and warning lines. Pure: every input is passed in; it never calls
  `resolve_claude_settings_path` (cli layer) and never reads `os.environ`/`Path.home()`.
- `ClaudeSettingsEnvError(RuntimeError)` — message only (first finding + `(+N more)`).
  Subclassing `RuntimeError` makes iCoder's existing `Environment setup failed` path show
  it cleanly.
- `raise_if_overridden(...) -> list[str]` — raises on errors, returns the warnings.
  Used by the callers that raise (provider, iCoder); the callers that print (setup
  `--check`, `run_session`, verify) use `scan_claude_settings_env` directly.

Sources, highest Claude Code precedence first: managed file (+ drop-ins, if confirmed), `--settings`
file (only where mcp-coder passes `--settings`), `<cwd>/.claude/settings.local.json`,
`<cwd>/.claude/settings.json`, user settings (`$CLAUDE_CONFIG_DIR/settings.json`, else
`<home>/.claude/settings.json`, home = `USERPROFILE` on Windows / `HOME` on POSIX, both
from the passed env). Rules: de-duplicate by resolved, normcased path; read JSON with
`utf-8-sig`; key match case-insensitive on Windows, exact on POSIX; a missing file is
silently skipped, an unreadable/malformed file is a warning.

### 2. Call sites (who scans what)

| Caller | cwd | `--settings` scanned | Env passed | On finding |
|---|---|---|---|---|
| `ask_claude_code_cli_stream` (Claude provider choke point: every `prompt_llm` Claude call) | call's `cwd` or `os.getcwd()` | call's `settings_file` | `os.environ` + `env_vars` | raise before first `yield` / before spawn |
| `session_setup.run_session` (only when Claude will start) | session cwd | no | `build_subprocess_env(spec, cwd)` | print, pause, return (before `setup --refresh`) |
| `setup_icoder_environment` (Claude provider only) | `project_dir` | resolved `settings_file` (new param) | `os.environ` + effective env | raise → `Environment setup failed` |
| `setup --check` (`cli/commands/setup.py`) | resolved `--project-dir` | no | `os.environ` | exit `11` |
| `verify` PROJECT section | `project_dir` | only with the Claude provider | `os.environ` | `[ERR]` row + hint; Claude provider also skips LLM TEST |

Not checked: `prepare_llm_environment` (provider-agnostic), `build_subprocess_env`
(pure helper), langchain / copilot (Claude settings never reach them). No change to the
Jenkins command templates: the provider raise ends the workflow at its `*_failed` label.
`.importlinter` needs no change (`install` never imports `llm`; the `setup --check`
wiring lives in `cli/commands/setup.py`).

### 3. `mcp-coder setup --check` exit codes (changed in place)

`0` OK · `10` warnings only (outdated, no record, malformed settings file, and every case
that returns `2` today) · `11` guarded variable overridden (outranks `10`). Result is
`max(setup_rc, env_rc)`. The env check runs even when the setup config fails to load or
the project dir is missing. `1`/`2` stay reserved for tracebacks/argparse/unhandled
exceptions, which launchers treat as unknown codes.

### 4. Shell launchers — exact exit-code comparison

`claude.bat`, `claude.sh` (existing block replaced) and `claude_local.bat`,
`claude_local.sh` (block added): `0` start · `10` pause ("Press Enter to start Claude
anyway"; `claude_local.*` also name `tools\reinstall_local.bat` / `tools/reinstall_local.sh`)
· `11` exit non-zero · other: `claude.*` fail closed ("setup check could not run (exit N),
fix or upgrade the tool env"), `claude_local.*` print "setup check could not run (exit N)"
and pause. Batch captures `!errorlevel!` into a variable (no `if errorlevel N`); bash
captures `rc=$?` after a plain call.

### 5. implement failure comment

`task_processing.process_single_task`'s generic `except Exception` around `prompt_llm`
passes the exception text as `TaskOutcome` detail → the existing `core.py` path posts it
instead of "Task processing failed". Reason stays `error` → `general` → `implementing_failed`.

### 6. Test isolation

Autouse fixture in `tests/conftest.py` points `CLAUDE_CONFIG_DIR` at a tmp dir and patches
`MANAGED_SETTINGS_FILES` to a missing tmp path, so tests never read the real user/managed
settings. Tests marked `claude_cli_integration` / `llm_integration` are exempt: they spawn
the real Claude, whose credentials live in the config dir.

## Files

### Created
- `tests/llm/test_claude_settings.py` — scanner unit tests
- `tests/launchers/__init__.py`
- `tests/launchers/test_launchers_cmd.py` — `.bat` launchers through `cmd.exe` (win32 only)
- `tests/launchers/test_launchers_bash.py` — `.sh` launchers through bash (skipped on win32 / no bash)

### Modified — source
- `src/mcp_coder/llm/claude_settings.py` — scanner, error, constants, docstring
- `src/mcp_coder/llm/providers/claude/claude_code_cli_streaming.py` — provider check
- `src/mcp_coder/workflows/implement/task_processing.py` — exception text as detail
- `src/mcp_coder/workflows/vscodeclaude/session_setup.py` — `run_session` check + pause
- `src/mcp_coder/icoder/env_setup.py` — `settings_file` param + check
- `src/mcp_coder/cli/commands/icoder.py` — pass `settings_file`
- `src/mcp_coder/cli/commands/setup.py` — 0/10/11, env check, docstrings
- `src/mcp_coder/cli/parsers.py` — `--check` help text
- `src/mcp_coder/cli/commands/verify.py` — scan, LLM TEST gate
- `src/mcp_coder/cli/commands/verify_sections.py` — pass findings into PROJECT section
- `src/mcp_coder/cli/commands/verify_setup.py` — `claude_settings_rows`

### Modified — launchers
- `claude.bat`, `claude.sh`, `claude_local.bat`, `claude_local.sh`

### Modified — tests
- `tests/conftest.py` — autouse isolation fixture
- `tests/llm/providers/claude/test_claude_code_cli_streaming.py`
- `tests/workflows/implement/test_task_processing.py`
- `tests/workflows/vscodeclaude/test_session_setup_flow.py`
- `tests/icoder/test_env_setup.py` (+ any iCoder command test asserting the old call)
- `tests/cli/commands/test_setup_command.py`
- `tests/install/test_setup_integration.py`
- `tests/cli/commands/test_verify_setup.py`, `tests/cli/commands/test_verify_llm_test_section.py`

### Modified — docs
- `docs/repository-setup/claude-code.md`, `docs/environments/environments.md`,
  `docs/configuration/setup.md`, `docs/cli-reference.md`

## Steps

1. Scanner + test-isolation fixture
2. Claude provider check
3. implement failure comment carries the exception text
4. `run_session` check
5. iCoder check
6. `setup --check` exit codes 0/10/11
7. `.bat` launchers + cmd tests
8. `.sh` launchers + bash tests
9. `verify` rows and LLM TEST gate
10. Docs

## Known limitations (out of scope, from the issue)

MDM / registry / server-managed policies; a `--settings` typed on the launcher command
line; `claude mcp list` calls and the direct `claude` lines in Jenkins
`DEFAULT_TEST_COMMAND*`.
