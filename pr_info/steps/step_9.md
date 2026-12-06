# Step 9 — `verify`: PROJECT rows and LLM TEST gate

## LLM prompt

> Read `pr_info/steps/summary.md` (section 2) and this file. Implement step 9 only: add
> the tests to `tests/cli/commands/test_verify_setup.py` and
> `tests/cli/commands/test_verify_llm_test_section.py` first, then the code changes.
> Run pylint, mypy and the fast unit tests (`-n auto`, integration markers excluded);
> all must pass. One commit.

## WHERE

- `src/mcp_coder/cli/commands/verify_setup.py` — new `claude_settings_rows`
- `src/mcp_coder/cli/commands/verify_sections.py` — `_print_project_section`
- `src/mcp_coder/cli/commands/verify.py` — `_run_verify`
- tests above (+ any existing test asserting `_print_project_section`'s call)
- `tests/cli/commands/conftest.py` — the autouse `_mock_print_project_section` fixture:
  give its side_effect `_header` a 4th parameter, `claude_env=None`
  (`def _header(_project_dir, _symbols, out, claude_env=None) -> bool`), so it accepts
  the new `claude_env` argument and the existing `_run_verify` tests don't raise
  `TypeError`. It still prints the header and returns True.

## WHAT

```python
# verify_setup.py
def claude_settings_rows(
    errors: list[EnvOverride],
    warnings: list[str],
    symbols: dict[str, str],
    out: SectionBuilder,
    *,
    indent: int = 4,
) -> bool:
    """Add one [ERR] row + hint per override and one [WARN] row per unreadable file.

    Returns:
        False if any override was found.
    """

# verify_sections.py
def _print_project_section(
    project_dir: Path,
    symbols: dict[str, str],
    out: SectionBuilder,
    claude_env: tuple[list[EnvOverride], list[str]] = ([], []),
) -> bool: ...
```

## ALGORITHM

```
for o in errors:  out.add(Row("Claude settings", symbols["failure"], f"{o.file}: env.{o.key} overrides the launcher's value", indent))
                  out.add(hint_row(f"-> remove key {o.key} from {o.file}"))
for w in warnings: out.add(Row("Claude settings", symbols["warning"], w, indent))
return not errors
```

`verify.py` (`_run_verify`):
```
settings_file = resolve_claude_settings_path(...)        # moved above the PROJECT section
claude_env = scan_claude_settings_env(project_dir, settings_file=settings_file if active_provider == "claude" else None, env=os.environ)
project_ok = _print_project_section(project_dir, symbols, out, claude_env)
claude_env_blocked = active_provider == "claude" and bool(claude_env[0])
run_llm_test = mcp_config_ok is not False and not claude_env_blocked   # after mcp_config_ok is known
```
Replace the three LLM TEST gates (`out.open("LLM TEST")`, the smoke test, the test prompt)
by `run_llm_test` (the smoke test keeps its `mcp_config_resolved and` part).

## HOW

- `_print_project_section` calls `claude_settings_rows(*claude_env, symbols, out, indent=2)`
  right after `setup_rows`, `ok = ... and ok`.
- No change to `verify_exit_code.py`: an override makes `project_ok` False → exit 1.
- With langchain/copilot the `--settings` file is not scanned and LLM TEST still runs; the
  `[ERR]` rows for managed/project/user findings still fail verify.
- No row when nothing is found.

## Tests (first)

`test_verify_setup.py` (`claude_settings_rows`):
- one override → `[ERR]` row with file + key, hint row "remove key X from <file>", returns False
- warning only → `[WARN]` row, returns True; nothing → no rows, True

(`EnvOverride` is built directly here, so its `file` is a fixed string — no display-path issue.)

`test_verify_llm_test_section.py` (orchestration, same patching style as the file):

Getting past the autouse mock: these tests patch the real function back in —
`patch("mcp_coder.cli.commands.verify._print_project_section", verify_sections._print_project_section)`
inside the test (a test-local patch is applied after the autouse one and wins). The
PROJECT section then renders its real rows, including the new `Claude settings` row, and
its return value feeds `project_ok` → exit code. Add a control case so the exit code
assertions prove something: the same project dir **without** the guarded key → no
`Claude settings` row and exit code 0 (the real section's other rows must not fail on
their own; if they do, fix the test project setup, not the assertion).

Path assertions: on Windows `tmp_path` sits under `USERPROFILE`, so the scanner shows the
file as `~\...`. Match the key plus the path tail (`".claude" in line and
"settings.json" in line and "VIRTUAL_ENV" in line`), never `str(tmp_path / ...)`.

- control: Claude provider, clean project settings → no `Claude settings` row, LLM TEST
  runs, exit code 0
- Claude provider + guarded key in project `.claude/settings.json` → PROJECT output has a
  `Claude settings` `[ERR]` row naming the key and `settings.json`, no "LLM TEST" header,
  `prompt_llm` and the smoke test not called, exit code 1
- Claude provider + guarded key only in the `--settings` file → `[ERR]` row naming the
  key and the `--settings` file name, no "LLM TEST" header, `prompt_llm` not called,
  exit code 1
- langchain provider + guarded key in project settings → PROJECT `[ERR]` row, LLM TEST
  runs, exit code 1
- langchain provider + guarded key only in the `--settings` file → no `Claude settings`
  row, LLM TEST runs, exit code 0

Both `--settings`-only tests (Claude and langchain) patch
`mcp_coder.cli.commands.verify.resolve_claude_settings_path` inside the test to return
the `--settings` file path (`return_value=str(settings_path)`). This overrides the
autouse `_mock_resolve_claude_settings_path` fixture (`tests/cli/commands/conftest.py`),
which returns `None`. Without that patch the Claude test never scans the file (no
`[ERR]` row, no exit code 1) and the langchain test passes without testing anything.
