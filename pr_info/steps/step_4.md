# Step 4 — `run_session` check (vscodeclaude)

## LLM prompt

> Read `pr_info/steps/summary.md` (section 2) and this file. Implement step 4 only: add
> the tests to `tests/workflows/vscodeclaude/test_session_setup_flow.py` first, then the
> check in `session_setup.py`. Run pylint, mypy and the fast unit tests (`-n auto`,
> integration markers excluded); all must pass. One commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/session_setup.py`
- `tests/workflows/vscodeclaude/test_session_setup_flow.py`

## WHAT

```python
def _claude_settings_ok(spec: SessionSpec, cwd: Path) -> bool:
    """Scan the Claude settings before a session that starts Claude.

    Returns:
        False after printing the findings and pausing; True otherwise.
    """
```

## ALGORITHM

```
if not (spec.is_intervention or spec.commands): return True     # 0 commands: no Claude
errors, warnings = scan_claude_settings_env(cwd, settings_file=None, env=build_subprocess_env(spec, cwd))
for w in warnings: print(f"WARNING: {w}")
if not errors: return True
for e in errors: print(f"ERROR: {e.message}")
input("Claude not started (Enter to close)...")
return False
```

## HOW

In `run_session`, right after `print(render_banner(spec))` and before the
`mcp-coder setup --refresh` call: `if not _claude_settings_ok(spec, cwd): return`.
- No `--settings` source: `build_claude_argv` passes none.
- The own `input()` is needed: `main()` pauses only on exceptions and the launcher's
  `|| pause` only on a non-zero exit.
- Import `scan_claude_settings_env` from `...llm.claude_settings` (module already imported).
- Update the `run_session` docstring (order: banner → settings check → setup → orchestrate).

## Tests (first)

Use the existing `fake_run` fixture and `builtins.input` patch pattern.
Path assertions: on Windows `tmp_path` sits under `USERPROFILE`, so the scanner shows the
file as `~\...`. Match the key plus the path tail (`"settings.json"`), never
`str(tmp_path / ...)`.
- Guarded key in `cwd/.claude/settings.json`, one command → no `subprocess.run` call
  (setup not run), output contains `ERROR:` and the key, `input` called once.
- Same file, zero commands and not intervention → flow unchanged (setup runs, no prompt).
- Intervention spec with the finding → stops too.
- Malformed settings file → `WARNING:` printed, flow continues.
