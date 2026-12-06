# Step 7 — `.bat` launchers + cmd.exe tests

## LLM prompt

> Read `pr_info/steps/summary.md` (section 4) and this file. Implement step 7 only: write
> `tests/launchers/test_launchers_cmd.py` first, then update `claude.bat` and add the
> block to `claude_local.bat`. Run pylint, mypy and the fast unit tests (`-n auto`,
> integration markers excluded); all must pass. One commit.

## WHERE

- `claude.bat` (replace Step 5b), `claude_local.bat` (add block after "Step 6: Set env vars", before the "Starting Claude Code" echo)
- `tests/launchers/__init__.py` (new, empty docstring module), `tests/launchers/test_launchers_cmd.py` (new)

## WHAT — `claude.bat` block

```bat
REM === Step 5b: Project setup check (mcp-coder setup --check) ===
REM Exit codes: 0 OK, 10 warnings, 11 a Claude settings file overrides a launcher variable.
"!MCP_CODER_VENV_PATH!\mcp-coder.exe" setup --check --project-dir "%CD%"
set "SETUP_RC=!errorlevel!"
if "!SETUP_RC!"=="0" goto :setup_checked
if "!SETUP_RC!"=="10" goto :setup_warned
if "!SETUP_RC!"=="11" goto :setup_blocked
echo ERROR: setup check could not run ^(exit !SETUP_RC!^), fix or upgrade the tool env
exit /b 1
:setup_blocked
echo ERROR: Claude not started - remove the key named above from the Claude settings file.
exit /b 1
:setup_warned
echo.
set /p "_SETUP_PAUSE=Press Enter to start Claude anyway "
:setup_checked
```

`claude_local.bat` — same shape, `"!MCP_CODER_VENV_PATH!\mcp-coder.exe"`, with:
- `10`: also `echo Update the project env with: tools\reinstall_local.bat` before the pause
- other: `echo WARNING: setup check could not run ^(exit !SETUP_RC!^)` then the same
  pause (no exit) — the tool env is the editable `.venv`, which the branch may have broken
- `11`: same as `claude.bat`

## HOW

- Never `if errorlevel N` (≥ N, false for negative codes): capture `!errorlevel!` and
  compare strings exactly.
- Keep the messages outside `( ... )` blocks (goto labels) so parentheses need no block escaping.

## Tests (first) — `tests/launchers/test_launchers_cmd.py`

Follow `tests/workflows/coordinator/test_command_templates_windows_cmd.py`
(`execute_subprocess`, `COMSPEC /c`, `pytestmark = skipif(sys.platform != "win32")`).

Helper `_run(tmp_path, launcher: str, setup_rc: int) -> tuple[int, str]`:
- project dir `tmp_path / "proj"`; copy the launcher text from the repo root with
  rewrites so stubs can replace the executables:
  - `\mcp-coder.exe"` → `\mcp-coder.cmd"`, `\mcp-workspace.exe"` → `\mcp-workspace.cmd"`,
    `\mcp-tools-py.exe"` → `\mcp-tools-py.cmd"`
  - lines starting with `"!MCP_CODER_VENV_PATH!\` get a `call ` prefix (a `.cmd` run
    without `call` never returns)
  - `C:\Users\%USERNAME%\.local\bin\claude.exe %*` → `call claude.cmd %*`
- stubs (`newline="\r\n"`): `mcp-coder.cmd` (`if "%1"=="setup" exit /b {setup_rc}` /
  `exit /b 0`), `mcp-workspace.cmd` (`echo mcp-workspace stub`), `claude.cmd`
  (`echo CLAUDE_STUB`) on PATH.
- `claude.bat`: stubs in `tmp_path/tool/Scripts`, env `VIRTUAL_ENV=tmp_path/tool` (external
  tool env, no project `.venv`).
- `claude_local.bat`: stubs in `proj/.venv/Scripts` plus `activate.bat`
  (`set "VIRTUAL_ENV=<proj>\.venv"` and `set "PATH=<proj>\.venv\Scripts;%PATH%"`);
  `env_remove=["VIRTUAL_ENV"]`.
- `input_data="\n"` for the pause; `timeout_seconds=60`.

Parametrized cases (both launchers unless noted):
- `0` → `CLAUDE_STUB` in stdout, no "Press Enter"
- `10` → "Press Enter to start Claude anyway" and `CLAUDE_STUB`; `claude_local.bat` also
  `tools\reinstall_local.bat`
- `11` → non-zero exit, no `CLAUDE_STUB`
- `2` and `-1` → `claude.bat`: non-zero, "setup check could not run (exit N)", no
  `CLAUDE_STUB`; `claude_local.bat`: "setup check could not run (exit N)", "Press Enter",
  `CLAUDE_STUB`
