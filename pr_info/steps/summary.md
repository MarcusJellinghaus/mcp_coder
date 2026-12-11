# Summary — Retire the unused pytest marker `integration` (#1756)

## Goal

Remove the pytest marker `integration`. It is registered in `pyproject.toml`, and one
test class carries it only as a second tag next to `claude_cli_integration`. mcp-tools-py's
`test@unattended` runs one pytest call per registered `*integration` marker, so the
`integration` group selects 0 tests on every run and produces "No Tests Found"
warnings/errors (UNSTABLE Jenkins builds).

## Architectural / design changes

There are no code or architecture changes. This is configuration and test hygiene:

- **Marker registry** (`[tool.pytest.ini_options].markers` in `pyproject.toml`): one entry fewer.
  `test@unattended` builds its groups from the registered markers, so the empty
  `integration` group disappears without any change to mcp-tools-py.
- **Unit filter** (the `-m "not … and not …"` expression in `.claude/CLAUDE.md`, the
  PyCharm `.run` config and the performance-stats `.bat`): loses its last clause
  `and not integration`. This is **required** in the same commit: the repo runs pytest
  with `--strict-markers`, and an unregistered name in a `-m` expression fails with
  exit code 4. The filter still selects the same tests (measured: 12,364 identical
  node IDs).
- **Test fixture string** `UNIT` in `tests/tools/workflow_timing/test_llm_timing.py`
  mirrors the CLAUDE.md unit filter. It is test input for `_pytest_columns`, not a pytest
  selection. It stays over 200 characters, so its truncation premise still holds, and
  `_pytest_columns` only looks for `\bnot\b` and test paths, so every expected result is
  unchanged.

Unchanged on purpose:

- `.claude/CLAUDE.md` line "The unit filter excludes every marker ending in `integration`" — still true.
- `docs/configuration/toolkits.md` — describes the "ending in `integration`" rule only.
- The `# Regenerate snapshot baselines…` comment in `pyproject.toml` — belongs to `textual_integration`.
- `.github/workflows/ci.yml` — does not name `integration`.

## Files modified

| File | Change |
|------|--------|
| `tests/integration/test_claude_cwd_integration.py` | remove `@pytest.mark.integration` (line 43) |
| `pyproject.toml` | remove `"integration: general integration tests",` (line 186) |
| `.claude/CLAUDE.md` | remove ` and not integration` from the two unit-filter lines (101, 104); remove `` , `integration` `` from the "Markers:" line (110) |
| `.run/pytest in tests - just unit tests.run.xml` | remove ` and not integration` from the `-m` value (line 14) |
| `tools/get_pytest_performance_stats.bat` | remove ` and not integration` from the `-m` value (line 62) |
| `tests/tools/workflow_timing/test_llm_timing.py` | trim ` and not integration` from `UNIT` (line 39) |

No files or folders are created (besides these plan files).

## Steps

Everything is one step and one commit. Splitting it breaks `--strict-markers`: the
registration, the decorator and the `-m` filter strings must change together.

- [Step 1](./step_1.md) — remove the marker, its single use and every filter clause naming it.
