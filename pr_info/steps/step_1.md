# Step 1 — Packaging extras, install extras and tool configuration

See [summary.md](./summary.md) for context (issue #1606, design changes, file list).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement Step 1 only: add the `hub`, `hub-test` and `hub-test-win` extras, switch
> `[tool.mcp-coder.install] extras` to `"dev,hub-test-win"`, and update the pylint, mypy and
> deptry configuration in `pyproject.toml`; add the three rows to
> `docs/configuration/optional-dependencies.md`; drop the version floor in
> `docs/hub/architecture.md` §7. Do not add the test marker, tests or CI changes (Step 2).
> Run the checks listed below, format, and make exactly one commit.

## TDD note

Configuration only — no new test. The existing suite plus deptry / pylint / mypy verify it.
(The issue states no test asserts these lists.)

## WHERE

- `pyproject.toml`
- `docs/configuration/optional-dependencies.md`
- `docs/hub/architecture.md`

## WHAT / HOW

### `pyproject.toml` — `[project.optional-dependencies]`

Add after the `python` extra, before `dev` (do **not** add them to `dev` or `test`):

```toml
# Hub desktop window (hub.ui, D-10): Qt for Python. No minimum: no feature needs one.
hub = ["PySide6"]

# Hub UI tests (hub_ui_integration): Qt without the add-ons + pytest-qt.
# Not in dev / test: plain dev installs and Ubuntu CI stay Qt-free; the CI
# integration-tests job installs it explicitly.
hub-test = ["PySide6-Essentials", "pytest-qt"]

# [hub-test] on Windows only, nothing elsewhere — used by [tool.mcp-coder.install].
hub-test-win = ["mcp-coder[hub-test]; sys_platform == 'win32'"]
```

### `pyproject.toml` — `[tool.mcp-coder.install]`

Comment **above** the section header, then change `extras` (keep it a comma-separated string —
`get_install_extras` rejects a list):

```toml
# hub-test-win installs [hub-test] on Windows only. `mcp-coder setup` also runs
# on Linux (Linux executor image, Ubuntu vscodeclaude-template-install CI job)
# without Qt system libraries, and pytest-qt imports Qt at pytest_configure, so
# an unconditional [hub-test] would break every pytest run there.
[tool.mcp-coder.install]
# Extras `mcp-coder install` passes to `uv` when provisioning this repo.
extras = "dev,hub-test-win"
```

### `pyproject.toml` — pylint

```toml
# Allow pylint to analyse C-extension modules (win32gui, win32process, PySide6)
extension-pkg-allow-list = ["win32gui", "win32process", "PySide6"]
```

### `pyproject.toml` — mypy

Add after the `pytest_textual_snapshot` override:

```toml
[[tool.mypy.overrides]]
# Test-only plugin ([hub-test]); the CI mypy job installs .[typecheck,hub], which lacks it
module = ["pytestqt.*"]
ignore_missing_imports = true
```

### `pyproject.toml` — deptry

- `optional_dependencies_dev_groups = ["dev", "types", "typecheck", "test", "tui", "hub-test", "hub-test-win"]`
- Under `[tool.deptry.package_module_name_map]` add, with a one-line comment:
  ```toml
  # Without the map deptry guesses the module name `pyside6`.
  PySide6 = ["PySide6"]
  ```
- `[tool.deptry.per_rule_ignores]` `DEP002`: add `"PySide6"` with a comment:
  `# PySide6: declared in [hub], imported in src/ only once hub.ui uses it (H1b removes this entry).`
  Result: `DEP002 = ["mcp-tools-py", "PySide6"]`.

### `docs/configuration/optional-dependencies.md`

Add three rows to the "Extras overview" table, after `python` / before `dev` (match table style):

| Extra | What it enables | When to install |
|---|---|---|
| `hub` | `PySide6` — the hub's desktop window (`hub.ui`) | Using the hub |
| `hub-test` | `PySide6-Essentials` + `pytest-qt` for the `hub_ui_integration` tests | CI integration-tests job; not part of `dev` / `test` |
| `hub-test-win` | `[hub-test]` on Windows only, nothing elsewhere | Named in `[tool.mcp-coder.install] extras`, so Windows setups get Qt and Linux setups stay Qt-free |

### `docs/hub/architecture.md` §7

`- Extra \`hub = ["PySide6>=6.x"]\` (D-10).` → `- Extra \`hub = ["PySide6"]\` (D-10).` (rest of the line unchanged).

## ALGORITHM

None (configuration).

## DATA

`get_install_extras(repo_root)` now returns `"dev,hub-test-win"`.

## Checks (all must pass)

1. `mcp__mcp-tools-py__run_pylint_check`
2. `mcp__mcp-tools-py__run_mypy_check`
3. `mcp__mcp-tools-py__run_pytest_check` with the fast-unit-test filter from `.claude/CLAUDE.md`
4. `mcp__mcp-tools-py__run_ruff_check`
5. `mcp__mcp-tools-py__run_deptry_check`
6. `mcp__mcp-tools-py__run_vulture_check`, `run_lint_imports_check`, `run_tach_check`

If a check fails because of these configuration entries and the fix needs anything beyond the entries
listed in this step, write one line to `pr_info/.blocked.txt` and stop.

## Commit

Run `mcp__mcp-tools-py__run_format_code`, then commit (explicit `paths`):
`build(hub): add hub / hub-test extras and Qt tool configuration`
