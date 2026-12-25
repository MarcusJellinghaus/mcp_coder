# Summary — #1225: don't assume a `dev` extra on the `--source local --use-sync` route

## Problem

`mcp-coder setup` (built-in `python` step = `mcp-coder install --source local --use-sync`)
fails in a repo that has a `pyproject.toml` but no `dev` extra:

1. With no declared extras, `InstallConfig.from_args` falls back to `dev` unchecked →
   `uv sync --extra dev` rejects the unknown extra.
2. `phase_overrides` always ends with `uv pip install -e <repo> --no-deps` → fails when the
   repo is not a package (tool settings / `[dependency-groups]` only).

## Behaviour after the change (local + `--use-sync` only)

**Extras** — only when neither `--extras` nor `[tool.mcp-coder.install] extras` declares any
(declared extras go to uv unchanged):

| Project shape | Outcome | Extras passed |
|---|---|---|
| no `pyproject.toml` | `dev` | `dev` (as today) |
| `[project]`, `dynamic` lists `optional-dependencies` | `dev` | `dev` |
| `[project]` with a static extra whose normalised name is `dev` | `dev` | `dev` |
| `[project]` otherwise | `none` | none → plain `uv sync` |
| no `[project]`, `[tool.uv.workspace]` | `dev` | `dev` |
| no `[project]`, packaged (`[build-system]`, `[tool.poetry]`, `setup.py`, `setup.cfg` with `[metadata]`/`[options]`) | `dev_fails` | `dev` (keeps failing, as today) |
| no `[project]`, otherwise (tool settings / `[dependency-groups]`) | `none` | none → plain `uv sync` |

Plain `uv sync` installs a `dev` dependency group by itself when uv's default groups include it;
no code is needed for that.

**Editable re-link at the end of `phase_overrides`** — decided whether or not extras are declared:

| Project shape | Mode |
|---|---|
| `[tool.uv] package = false` (always wins) | `skip` — log it |
| `[project]` + `[build-system]` | `required` (as today) |
| `[project]` without `[build-system]` | `try` — on failure log it and continue |
| no `[project]`: workspace root, or not packaged | `skip` — log it |
| no `[project]`, packaged; or no `pyproject.toml` | `required` (as today) |

All other routes (`--source git`, `pypi`, plain local without `--use-sync`) keep `dev` and `required`.

**Launch warning** (`session_launch._warn_python_policy`): stays one warning; its text names the
outcome — installs `dev` / plain `uv sync` / setup will fail, declare the extras.

## Architectural / design changes

- **One shared detection function**, `get_python_install_defaults(project_dir)` in
  `src/mcp_coder/utils/pyproject_config.py`. It lives in `utils` because the launch warning
  (`workflows`) may not import `install` (tach layering), and both must use the same detection so
  they can't drift apart. No new module: `pyproject_config` already owns the pyproject readers that
  both callers use.
- It returns a small frozen dataclass `PythonInstallDefaults(extras_outcome, editable)`:
  - `extras_outcome: Literal["dev", "none", "dev_fails"]` — install maps `"none"` → `""` and the
    other two → `_DEFAULT_EXTRAS` (`"dev"` stays defined in one place, `install/_env.py`); the
    launch warning picks its text from it.
  - `editable: Literal["required", "try", "skip"]`.
- `InstallConfig` gains one field, `editable`, resolved in `from_args` (the existing "no phase sees
  a sentinel" rule). `phase_overrides` reads it in the one place where it re-links today.
- Malformed tables (`[project]`, `[tool]`, `[tool.uv]` not a table) are treated as absent — uv
  reports the real error. Invalid TOML still fails early (strict read), as today.
- `setup.cfg` packaging is detected with a line regex for a `[metadata]` / `[options]` header —
  no `configparser`, no parse-error branch.
- Extra names compared normalised (PEP 685: `re.sub(r"[-_.]+", "-", name).lower()`).
- Not changed: `_PYTHON_INPUTS` in `install/setup_state.py` (no `setup.py`/`setup.cfg`; no record
  migration), the changed-files contract for `uv.lock`, `phase_install_main`.

## Files

Modified:

- `src/mcp_coder/utils/pyproject_config.py` — `PythonInstallDefaults`, `get_python_install_defaults`
- `src/mcp_coder/install/_env.py` — `InstallConfig.editable`, extras resolution, docstrings
- `src/mcp_coder/install/_phases.py` — editable mode in `phase_overrides`, docstrings
- `src/mcp_coder/install/_runner.py` — module docstring (sequence)
- `src/mcp_coder/cli/commands/install.py` — `--extras` and `--use-sync` help texts
- `src/mcp_coder/workflows/vscodeclaude/session_launch.py` — warning text per outcome
- `tests/utils/test_pyproject_config_install.py`
- `tests/install/test_install_env.py`
- `tests/install/test_install_phases.py`
- `tests/workflows/vscodeclaude/test_validate_target_repo.py`
- `docs/cli-reference.md`, `docs/configuration/project-config.md`,
  `docs/configuration/setup.md`, `docs/repository-setup/README.md`,
  `docs/repository-setup/python.md`, `docs/getting-started/installation.md`

Created: none (besides these plan files).

## Steps

1. Detection function in `utils/pyproject_config.py` (+ tests).
2. Install uses it: extras fallback and editable mode on local + `--use-sync`; help texts and
   install docstrings (+ tests).
3. Launch warning text per outcome (+ tests).
4. Docs.
