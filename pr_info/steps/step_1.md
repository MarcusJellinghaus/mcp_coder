# Step 1 — Qt-free About text builder (`hub/core/about.py`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
> TDD: write `tests/hub/core/test_about.py` first, then `src/mcp_coder/hub/core/about.py`, then the `tach.toml` entry.
> Run the checks listed at the end; all must pass. One commit for the step.

## WHERE

- New: `src/mcp_coder/hub/core/about.py`
- New: `tests/hub/core/test_about.py` (plain unit tests, no marker)
- Modified: `tach.toml` — in the `[[modules]] path = "mcp_coder.hub"` block, add
  `{ path = "mcp_coder.mcp_workspace_git" },  # Checkout HEAD in Help → About`

## WHAT

```python
@dataclass(frozen=True)
class AboutInfo:
    text: str                    # "Version\n  ...\n\nEnvironment\n  ..."
    log_lines: tuple[str, str]   # the two startup lines

def version_commit(version: str) -> str | None: ...

def build_about(
    pyside_version: str,
    qt_version: str,
    *,
    version: Callable[[str], str] = importlib.metadata.version,
    distributions: Callable[[], Iterable[_DistributionLike]] = _mcp_coder_distributions,
    environ: Mapping[str, str] | None = None,          # None → os.environ
    head_sha: Callable[[Path], str | None] = get_latest_commit_sha,
) -> AboutInfo: ...
```

Private helpers (tested through `build_about`):

- `class _DistributionLike(Protocol): def read_text(self, filename: str) -> str | None: ...`
- `_mcp_coder_distributions()` → `importlib.metadata.distributions(name="mcp-coder")`
- `_package_dir() -> Path | None` → `Path(find_spec("mcp_coder").origin).resolve().parent.parent`, `None` when spec / origin missing
- `_install_kind(distributions) -> tuple[str, str | None]` → `(kind, commit_id)`, kind in `editable | git | installed | unknown`
- `_version(version, name) -> str` → `"unknown"` on `importlib.metadata.PackageNotFoundError`
- `_head(head_sha, package_dir) -> str` → first 9 chars of HEAD, `"unknown"` on `None`, missing dir, or any exception (`# pylint: disable=broad-exception-caught`)

## HOW

- Imports: `json`, `os`, `platform`, `sys`, `importlib.metadata`, `importlib.util`, `from mcp_coder.mcp_workspace_git import get_latest_commit_sha`, `from mcp_coder.utils.user_config import get_config_file_path`, `from . import log_handlers` (call `log_handlers.hub_log_path().parent` through the module, so the test conftest's patch applies), `from .settings import default_settings_path`.
- No PySide6, no `import mcp_coder` (tach), no `cli`.

## ALGORITHM

```
version_commit: _, sep, local = v.partition("+g"); return local.split(".", 1)[0] or None if sep else None
_install_kind: for dist in distributions(): raw = dist.read_text("direct_url.json"); skip None
    parse JSON (ValueError or non-dict → ("unknown", None))
    dir_info.editable truthy → ("editable", None); vcs_info dict → ("git", vcs_info.get("commit_id"))
    else → ("installed", None);   no entry had the file → ("installed", None)
install text: editable → f"editable → {dir} (HEAD {head})"; git → f"installed (git {(commit_id or '')[:9] or version_commit or 'unknown'}) → {dir}"; else f"{kind} → {dir}"
```

`{dir}` is `_package_dir()` or `unknown`; HEAD is read from `_package_dir().parent`.

## DATA

`AboutInfo.text` (labels `label: value`, two-space indent, blank line between sections):

```
Version
  mcp-coder: 0.1.21.dev333+gdd429ee39 (commit dd429ee39)
  mcp-coder-utils: <version|unknown>
  mcp-workspace: <version|unknown>
  Python: <platform.python_version()>
  PySide6: <pyside_version>
  Qt: <qt_version>

Environment
  Python interpreter: <sys.executable>
  Environment root: <sys.prefix>
  mcp-coder: <install text>
  MCP_CODER_VENV_DIR: <value|not set>
  VIRTUAL_ENV: <value|not set>
  Logs folder: <hub_log_path().parent>
  Hub settings: <default_settings_path()>
  User config: <get_config_file_path()>
```

The ` (commit <sha>)` suffix appears only when `version_commit` finds one.

`AboutInfo.log_lines`:

1. `f"mcp-coder hub {mcp_coder_version} (Python {python_version}, Qt {qt_version})"`
2. `f"environment: {sys.prefix}, mcp-coder {install text}"`

## Tests (`tests/hub/core/test_about.py`)

Fake distribution: a small class with `read_text(filename)` returning a given string or `None`. Always inject `version`, `distributions`, `environ`, `head_sha` — never assert real metadata.

- `version_commit`, parametrised: `0.1.21.dev333+gdd429ee39` → `dd429ee39`; `0.1.21.dev333+gdd429ee39.d20261210` → `dd429ee39`; `0.1.20` → `None`.
- Version line shows `(commit dd429ee39)` for a `+g` version, no suffix for a tagged release.
- Editable (first dist without the file, second with `{"url": "file:///x", "dir_info": {"editable": true}}`): text has `editable → ` and `(HEAD aaaaaaaaa)`; `head_sha` called once with `Path(mcp_coder.__file__).resolve().parent.parent.parent`.
- HEAD failure: `head_sha` returns `None` → `(HEAD unknown)`; `head_sha` raises `OSError` → `(HEAD unknown)`.
- Git install: `vcs_info.commit_id` of 40 chars → `installed (git <first 9>) → `; without `commit_id` → falls back to the version's `+g` sha.
- PyPI: no dist has the file (and empty iterable) → `installed → `.
- Unparseable `direct_url.json` (`"{not json"`) → `unknown → `.
- Missing package: `version` raises `PackageNotFoundError` for `mcp-workspace` → `mcp-workspace: unknown`; for `mcp-coder` → log line 1 starts `mcp-coder hub unknown (`.
- Env vars: `{"VIRTUAL_ENV": "C:/v"}` → `VIRTUAL_ENV: C:/v` and `MCP_CODER_VENV_DIR: not set`.
- Log lines: line 1 equals the exact format with injected version and `qt_version`; line 2 starts with `f"environment: {sys.prefix}, mcp-coder "`.
- Text starts with `Version\n` and contains `\n\nEnvironment\n`, `Python interpreter: {sys.executable}`, `PySide6: <given>`, `Qt: <given>`.

## Checks

- `run_pytest_check(markers=[<unit filter from CLAUDE.md>], extra_args=["tests/hub/core/test_about.py"])`
- `run_mypy_check`, `run_ruff_check`, `run_tach_check`, `run_lint_imports_check`
- If `run_tach_check` still reports `mcp_coder.hub` → `mcp_coder.mcp_workspace_git` after the `tach.toml` entry is added, write one line to `pr_info/.blocked.txt` and stop.
- `run_format_code` before the commit.

Commit message: `feat(hub): add Qt-free About text builder`
