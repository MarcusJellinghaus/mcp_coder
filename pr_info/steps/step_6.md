# Step 6 — `setup --check` exit codes 0 / 10 / 11

## LLM prompt

> Read `pr_info/steps/summary.md` (section 3) and this file. Implement step 6 only:
> update/add the tests in `tests/cli/commands/test_setup_command.py` and
> `tests/install/test_setup_integration.py` first, then change `cli/commands/setup.py`
> and the `--check` help in `cli/parsers.py`. Run pylint, mypy and the fast unit tests
> (`-n auto`, integration markers excluded); all must pass. One commit.

## WHERE

- `src/mcp_coder/cli/commands/setup.py` — `execute_setup`, `_execute_check`, new `_check_claude_env`
- `src/mcp_coder/cli/parsers.py` — `--check` help
- `tests/cli/commands/test_setup_command.py`, `tests/install/test_setup_integration.py`

## WHAT

```python
CHECK_OK = 0
CHECK_WARNINGS = 10
CHECK_ENV_OVERRIDDEN = 11

def _execute_check(project_dir: Path, skip_overrides: bool) -> int: ...
def _check_setup_state(project_dir: Path, skip_overrides: bool) -> int:  # 0 or 10
def _check_claude_env(project_dir: Path) -> int:                          # 0, 10 or 11
```

## ALGORITHM

```
execute_setup: if args.check: return _execute_check(project_dir, args.skip_overrides)   # before is_dir()
_execute_check: setup_rc = 10 if not project_dir.is_dir() (log error) else _check_setup_state(...)
                return max(setup_rc, _check_claude_env(project_dir))
_check_setup_state: today's body; config ValueError / SetupCheckError -> log, 10; current -> 0; else print as today, 10
_check_claude_env: errors, warnings = scan_claude_settings_env(project_dir, settings_file=None, env=os.environ)
                   print WARNING lines, then ERROR lines (e.message); 11 if errors else 10 if warnings else 0
```

## HOW

- No `--settings` source: launchers pass none, and `resolve_claude_settings_path` would
  add files a launcher-started Claude never loads.
- cwd is the resolved `--project-dir` — not `resolve_claude_cwd` (it prints an OUTPUT line).
- The env check prints last, so the hard-stop line sits right above the launcher prompt.
- Non-check path unchanged (missing project dir still returns 1 there).
- Docstrings of `execute_setup` / `_execute_check`: 0 OK, 10 warnings only, 11 guarded
  variable overridden (outranks 10).
- Help text: `"Report whether setup is current; run no step. Exit 0 OK, 10 warnings
  (outdated, no setup record, errors), 11 a Claude settings file overrides a launcher
  variable."`

## Tests (first)

`test_setup_command.py`:
- existing `== 1` for outdated / no record under `--check` → `== 10`
- existing `== 2` (config error, `SetupCheckError`, missing project dir) → `== 10`
- new: current setup + guarded key in `tmp_path/.claude/settings.json` → 11, stdout names
  the file and key. On Windows `tmp_path` sits under `USERPROFILE`, so the scanner shows
  the file as `~\...`: match the key plus the path tail (`".claude"`, `"settings.json"`),
  never `str(tmp_path / ...)`. Same rule for every stdout path assertion in this step.
- new: config load fails + guarded key → 11 (env check still ran)
- new: missing project dir + guarded key in user settings (`$CLAUDE_CONFIG_DIR/settings.json`)
  → 11
- new: malformed settings file only → 10
- `--check --refresh` argparse test stays (exit 2)

`test_setup_integration.py`: `_run_setup` passes `env={**os.environ, "CLAUDE_CONFIG_DIR": str(<tmp dir>)}`;
outdated `== 1` → `== 10`.
