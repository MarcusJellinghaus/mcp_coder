# Step 1 — Detection function `get_python_install_defaults`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Write the tests first, then the code. This step adds a pure reader; nothing calls it yet.
Commit once, with tests and implementation, when the project's checks pass.

## WHERE

- `src/mcp_coder/utils/pyproject_config.py` — add next to `get_install_extras`.
- `tests/utils/test_pyproject_config_install.py` — add a test class.

## WHAT

```python
ExtrasOutcome = Literal["dev", "none", "dev_fails"]
EditableMode = Literal["required", "try", "skip"]


@dataclass(frozen=True)
class PythonInstallDefaults:
    """What the local uv.lock-honoring install does when no extras are declared."""

    extras_outcome: ExtrasOutcome
    editable: EditableMode


def get_python_install_defaults(project_dir: Path) -> PythonInstallDefaults:
    """Classify the project at project_dir for the `--source local --use-sync` route.

    Raises:
        TomlReadError: If pyproject.toml exists but cannot be read or parsed.
    """
```

Private helpers (module-level, small): `_table(value: Any) -> dict[str, Any]` (value if dict,
else `{}`), `_normalize_extra(name: str) -> str` (PEP 685:
`re.sub(r"[-_.]+", "-", name).lower()`), `_setup_cfg_packages(project_dir: Path) -> bool`
(regex `^\s*\[(metadata|options)\]\s*$` with `re.MULTILINE` on the file text read with
`errors="replace"`; missing file → False).

## HOW

- Reuse `_load_pyproject(project_dir, strict=True)`.
- New imports: `re`, `typing.Literal`.
- Non-table `project` / `tool` / `tool.uv` / `optional-dependencies` / non-list `dynamic` are
  treated as absent (no error).

## ALGORITHM

```
if not (project_dir / "pyproject.toml").exists(): return ("dev", "required")
data = _load_pyproject(strict=True); project = _table(data.get("project")); uv = _table(_table(data.get("tool")).get("uv"))
packaged = "build-system" in data or "poetry" in tool or setup.py exists or _setup_cfg_packages(dir)
if project: extras = "dev" if "optional-dependencies" in dynamic or any(_normalize_extra(k) == "dev" for k in opt_deps) else "none"
else: extras = "dev" if "workspace" in uv else ("dev_fails" if packaged else "none")
editable = "skip" if uv.get("package") is False else ("required" if "build-system" in data else "try") if project else ("required" if packaged and "workspace" not in uv else "skip")
```

## DATA

`PythonInstallDefaults(extras_outcome=..., editable=...)`, e.g.:

| Shape | Result |
|---|---|
| no pyproject.toml | `("dev", "required")` |
| `[project]` + `[build-system]`, extras `{test}` | `("none", "required")` |
| `[project]`, extras `{Dev}`, no build-system | `("dev", "try")` |
| `[project]`, `dynamic = ["optional-dependencies"]`, no build-system | `("dev", "try")` |
| `[project]` + `[build-system]`, `dynamic = ["optional-dependencies"]` | `("dev", "required")` |
| tool settings only / `[dependency-groups]` only | `("none", "skip")` |
| `[tool.uv.workspace]`, no `[project]` | `("dev", "skip")` |
| `[build-system]` only, `[tool.poetry]`, `setup.py`, `setup.cfg` with `[metadata]` | `("dev_fails", "required")` |
| `setup.cfg` with only `[flake8]` | `("none", "skip")` |
| `[tool.uv] package = false` with `[project]` + `[build-system]`, extras `{test}` | `("none", "skip")` |

## TESTS

- `tests/utils/test_pyproject_config_install.py`: new `TestGetPythonInstallDefaults`, one
  parametrised or individual test per row of the DATA table, plus: malformed TOML raises
  `TomlReadError`; `[project]` given as a non-table value is treated as absent.
- Slow / integration tests: none.
