# Summary: Run the toolkit contract test against CommandToolkit (#1947)

Part of epic #1945 (test tiers). Upstream `mcp_coder_utils.toolkit_contract.check_toolkit`
(MarcusJellinghaus/mcp-coder-utils#101, merged in PR #102) checks a toolkit against the
toolkit contract on a sample project. This change runs it against `CommandToolkit` in
mcp_coder's unit tests, so a later rule change in the contract fails this repo's CI.

Upstream API:

```python
check_toolkit(toolkit: Toolkit, project_dir: Path, *, failing_request: str = "test@quick") -> list[str]
```

It runs `failing_request` twice (it must be declared and report findings, with the same
keys both times), checks `describe()`, the finding keys, `fix_text`, `verify()` and
`prompt_fragments()`, and returns the broken rules (empty when the toolkit conforms).
Verify warnings and errors are not problems. Runs write into `project_dir`.

## Architectural / design changes

- **New shim `mcp_coder.utils.toolkit_contract`** re-exporting `check_toolkit`. One shim per
  upstream module; keeps the import out of `utils/toolkit.py`, which every toolkit load
  imports. Required by the CLAUDE.md rule "Always import through the local shims". The
  `mcp_coder_utils_isolation` import-linter contract gets an `ignore_imports` line for it,
  like the other shims. No production code calls the shim; only tests do.
- **No production behaviour changes.** `CommandToolkit` is unchanged.
- **Test helpers shared by conftest:** `_script`, `_exit_script`, `_writes_report` move from
  `tests/toolkits/command/test_toolkit_run.py` into `tests/toolkits/command/conftest.py`
  (moved, not copied). `_writes_report` changes from a `TestJunit` staticmethod to a
  module-level function with the same signature.
- **Contract test in the unit tier** (user decision, named exception to #1949's rule that a
  test starting a real process gets an `*integration` marker): it uses the existing
  `fake_npm` fixture (`tests/conftest.py`), whose commands are tiny local Python scripts.
- **Sample is a config dict, built in `tmp_path`:** `CommandToolkit(SAMPLE)`. `CommandToolkit`
  parses only the config passed to its constructor, so `CommandToolkit()` would check
  nothing. No checked-in sample project: `_run_step` deletes and rewrites the JUnit report
  inside `project_dir`, and `fake_npm` puts its scripts under `tmp_path`. The sample is not
  loaded through `load_toolkit()`: the autouse `_resolvable_formatter` fixture would swap in
  `PythonToolkit`.
- **No version pin** for mcp-coder-utils: siblings are installed from GitHub HEAD.

### Sample

Declares only `test` with depth `quick`, two steps, each with `timeout: 30`:

1. `["fakenpm", "pass"]` — default `exit-code` parser, script exits 0.
2. `["fakenpm", "test"]` — `parser: "junit"`, `report: "out/junit.xml"`; script writes a
   report with one passing and one failing testcase and exits 1.

Each run of `test@quick` → status `findings`, one finding with key `pkg.TestA::test_fail`,
non-empty `fix_text`. Both executables resolve on PATH via `fake_npm`, so `verify()` is clean.
After #1946 lands, the exit-code test step gets a verify `warning`; `check_toolkit` ignores
warnings, so the test still returns `[]`.

## Files

### Created

| File | Purpose |
|---|---|
| `src/mcp_coder/utils/toolkit_contract.py` | Shim re-exporting `check_toolkit` |
| `tests/utils/test_toolkit_contract_shim.py` | Shim identity test |
| `tests/toolkits/command/conftest.py` | Shared helpers `_script`, `_exit_script`, `_writes_report` |
| `tests/toolkits/command/test_toolkit_contract.py` | `check_toolkit(CommandToolkit(SAMPLE), tmp_path) == []` |

### Modified

| File | Change |
|---|---|
| `.importlinter` | `mcp_coder.utils.toolkit_contract -> mcp_coder_utils` in `mcp_coder_utils_isolation` `ignore_imports` |
| `.claude/CLAUDE.md` | Row for the new shim in the Shared Libraries table |
| `docs/architecture/toolkit-interface.md` | Contract section names both shims |
| `docs/architecture/architecture.md` | `utils/toolkit_contract` added to the shims row |
| `tests/toolkits/command/test_toolkit_run.py` | Helpers removed, imported from `.conftest` |

## Steps

1. Shim `mcp_coder.utils.toolkit_contract` + identity test + import-linter and doc edits.
2. Move `_script` / `_exit_script` / `_writes_report` into `tests/toolkits/command/conftest.py`.
3. Contract test `tests/toolkits/command/test_toolkit_contract.py`.

## Known precondition

A venv built before mcp-coder-utils PR #102 lacks `mcp_coder_utils.toolkit_contract`
→ ImportError at collection. CI installs siblings from GitHub HEAD.
