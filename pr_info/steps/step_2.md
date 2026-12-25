# Step 2 — Install uses the detection on `--source local --use-sync`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Step 1 (`get_python_install_defaults` in `src/mcp_coder/utils/pyproject_config.py`) must exist;
if it does not, write one line to `pr_info/.blocked.txt` and stop.
Write the tests first, then the code. Commit once, with tests and implementation, when the
project's checks pass.

## WHERE

- `src/mcp_coder/install/_env.py` — `InstallConfig`, `from_args`, comments/docstrings.
- `src/mcp_coder/install/_phases.py` — `phase_overrides`, its docstring and
  `phase_install_main`'s `Returns:` wording if it mentions an unconditional re-link.
- `src/mcp_coder/install/_runner.py` — module docstring.
- `src/mcp_coder/cli/commands/install.py` — `--extras` and `--use-sync` help texts.
- `tests/install/test_install_env.py`, `tests/install/test_install_phases.py`.

## WHAT

- `InstallConfig` gets a new field `editable: EditableMode` (import `EditableMode` from
  `..utils.pyproject_config`).
- `InstallConfig.from_args` — resolves `extras` and `editable` as below.
- `phase_overrides(config, uv_bin, py_v, is_editable)` — same signature; the re-link obeys
  `config.editable`.

## HOW

- `from_args` imports `get_python_install_defaults` alongside `get_install_extras`.
- The detection runs only when `args.source == "local" and args.use_sync`, after the existing
  strict reads (so a malformed file still aborts with the same error).
- `_DEFAULT_EXTRAS = "dev"` stays the only place that spells the default; update its comment.

## ALGORITHM

`from_args`:
```
if source == "local" and use_sync:
    d = get_python_install_defaults(local_path)
    fallback = "" if d.extras_outcome == "none" else _DEFAULT_EXTRAS; editable = d.editable
else: fallback, editable = _DEFAULT_EXTRAS, "required"
extras = args.extras if given else declared if declared is not None else fallback
```

`phase_overrides`, replacing the unconditional re-link:
```
if is_editable:
    if config.editable == "skip": log OUTPUT "--- skipping editable install of <path>: pyproject.toml declares no installable package"; return
    rc = run(relink_cmd, check=config.editable == "required", dry=..., retry_on=...)
    if rc != 0: log OUTPUT "--- editable install of <path> failed (exit <rc>); continuing: [project] has no [build-system]"
```
Both messages at `OUTPUT`, never WARNING (Jenkins marks WARNING builds UNSTABLE; a tolerated
path is not a warning).

## DATA

- `InstallConfig.editable`: `"required" | "try" | "skip"`; `"required"` on every route except
  local + `--use-sync`.
- Help texts:
  - `--extras`: default is the declared `[tool.mcp-coder.install] extras`, else `dev`; with
    `--source local --use-sync`, `dev` is still requested when the project defines it
    (statically or as a dynamic `optional-dependencies` extra), is a uv workspace root, or is
    packaged without a `[project]` table; plain `uv sync` only when the project is known not to
    define `dev`.
  - `--use-sync`: `uv venv` + `uv sync [--extra <extras>]` + GitHub overrides + editable
    `uv pip install -e . --no-deps`, skipped when the project is not a package.
- `_runner.py` module docstring: same sequence wording as the `--use-sync` help.

## TESTS

- `tests/install/test_install_env.py` (`TestExtrasResolution` and a new `TestEditableResolution`):
  - local + `use_sync`, `[project]` with static extras without `dev`, nothing declared →
    `extras == ""`.
  - local + `use_sync`, `[project]` with extra `Dev` → `extras == "dev"`.
  - local + `use_sync`, tool-settings-only pyproject → `extras == ""`, `editable == "skip"`.
  - local + `use_sync`, packaged without `[project]` (`[build-system]` only) → `extras == "dev"`.
  - local + `use_sync`, no pyproject.toml → `extras == "dev"`, `editable == "required"`.
  - declared `extras = "nope"` and `--extras nope` pass through unchanged on local + `use_sync`.
  - `setup.py`-only + `extras = ""` → `extras == ""`, `editable == "required"`.
  - `source="git"`, `source="pypi"`, local without `use_sync`, tool-only pyproject →
    `extras == "dev"`, `editable == "required"` (existing fallback tests stay green).
- `tests/install/test_install_phases.py` (`TestPhaseOverridesDryRun`, dry run via `--check`):
  - `skip`: no `-e` re-link line; the skip message is logged.
  - `try`: call `phase_overrides` directly with `_phases.run` monkeypatched to return 1 for
    the re-link → no `SystemExit`, failure message logged; `run` was called with
    `check=False`.
  - `required`: re-link runs with `check=True` (existing ordering test stays green).
  - local + `use_sync` on a `[project]` without `dev` → the `uv sync` line has no `--extra`.
- Slow / integration tests exercising this step: `install_integration`
  (`tests/install/test_install_integration.py`) and `setup_integration`
  (`tests/install/test_setup_integration.py`); both declare extras, so they must stay green
  unchanged.
