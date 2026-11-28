# Summary: `mcp-coder setup --check` (issue #1507)

## Goal

Detect a project setup that lags behind its inputs (lockfile, step list, missing
venv) in a standard checkout. A successful `mcp-coder setup` writes a record
`.mcp-coder/setup.json`; `mcp-coder setup --check` compares the project against
it and runs no step. `claude.bat` / `claude.sh` call the check before Claude
starts; `verify` shows the result; `tools/reinstall_local.*` become thin
wrappers over `mcp-coder setup --refresh` so the mcp-coder checkout gets a
record too.

Exit codes of `--check`: `0` current (also: no setup steps), `1` outdated or no
record, `2` error (invalid config, missing project dir, a `check` command that
cannot start or times out, `--refresh` given).

## Architectural / design changes

- **New step keys** (`argv` steps only): `inputs` (relative file paths, hashed)
  and `check` (argv, run in the project dir, exit 0 = current). On a `builtin`
  step both are errors, like `timeout`. `SetupStep` gets two fields with
  defaults, so existing positional constructions keep working.
- **One new module `install/setup_state.py`** owns the record and the check:
  - `step_hash` (SHA-256 of canonical JSON of `argv`/`builtin`, `inputs`,
    `check`; `skip_overrides` only for the `python` built-in),
  - `step_inputs` (the `python` built-in has the fixed inputs
    `pyproject.toml`, `uv.lock`; a missing file hashes as `"absent"`),
  - `_snapshot()` — the single function that builds the record content. Setup
    writes it; `--check` builds it again and compares. No duplicated logic.
  - `read_record` / `write_record` (with the gitignore probe),
  - `check_setup` (staged check, cheapest first, first reason wins) and the
    `check` runner (captured output, fixed `CHECK_TIMEOUT = 60`).
  - No record version key: an unparseable or wrong-shaped record is "no
    record"; a format change that alters step hashes reads as "setup steps
    changed".
- **Shared PATH overlay**: `setup_env_overlay(project_dir, after_python)` in
  `utils/executable.py` replaces the inline overlay in `run_setup`; `run_setup`,
  `check_setup` and `verify_setup.setup_rows` all use it.
- **`run_setup`** deletes the old record before the changed-files snapshot and
  writes the new one only after all steps and the changed-files check passed.
- **CLI**: `--check` is in an argparse mutually exclusive group with
  `--refresh` (argparse exits 2). `execute_setup` branches to the check; the
  exit-1 message is printed (stdout) with a copy-paste command naming
  `get_bin_dir(Path(sys.prefix)) / mcp-coder(.exe)`.
- **`verify`**: the Setup row's summary gets the state (`current`,
  `outdated: <reason>`, `no record`; the last two are warnings); `check[0]` is
  resolved statically with the `argv[0]` rule; missing declared inputs are
  warnings; a `check` that cannot start is an error, a timeout a warning.
- **Layers**: `setup_state.py` lives in `install` and imports only `utils` and
  `mcp_workspace_git` (both allowed by tach and import-linter). `cli` imports
  `install` (allowed). Nothing in `install` imports `workflows`.

## Files

Created:

- `src/mcp_coder/install/setup_state.py`
- `tests/install/test_setup_state.py`

Modified:

- `src/mcp_coder/utils/setup_config.py` — `inputs`, `check` keys
- `src/mcp_coder/utils/executable.py` — `setup_env_overlay`
- `src/mcp_coder/install/project_setup.py` — overlay helper, record delete/write
- `src/mcp_coder/cli/parsers.py` — `--check`
- `src/mcp_coder/cli/commands/setup.py` — check branch, message, exit codes
- `src/mcp_coder/cli/commands/verify_setup.py` — state, `check[0]`, inputs
- `claude.bat`, `claude.sh` — launcher check
- `tools/reinstall_local.bat`, `tools/reinstall_local.sh` — setup wrappers
- tests: `tests/utils/test_setup_config.py`, `tests/utils/test_executable.py`,
  `tests/install/test_project_setup.py`,
  `tests/cli/commands/test_setup_command.py`,
  `tests/cli/commands/test_verify_setup.py`
- docs: `docs/configuration/setup.md`, `docs/configuration/project-config.md`,
  `docs/cli-reference.md`, `docs/architecture/architecture.md`,
  `docs/environments/environments.md`, `docs/repository-setup/claude-code.md`,
  `docs/repository-setup/README.md`, `docs/repository-setup/internal.md`,
  `docs/getting-started/installation.md`

## Steps

1. Config keys `inputs` / `check` (+ schema docs).
2. Shared PATH overlay helper (refactor, no behaviour change).
3. Setup record: `setup_state.py` record part, wired into `run_setup` (+ docs).
4. Staged check `check_setup` and the `check` runner.
5. CLI `setup --check` (+ CLI / setup docs).
6. `verify` Setup row (+ docs).
7. Launchers `claude.bat` / `claude.sh` (+ docs).
8. `tools/reinstall_local.*` as setup wrappers (+ docs).

## Checks per step

After each step run pylint, mypy and the fast pytest selection from
`.claude/CLAUDE.md`, plus `run_lint_imports_check` and `run_tach_check` when
imports change, then `run_format_code` before the commit.
