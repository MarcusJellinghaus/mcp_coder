# Step 6 — Builds and download tools into `jenkins_tools`; `log_files.py`; package wiring

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`)
only. TDD: move/write the tests first, then the code. Run the summary's checks
(read the `tach.toml` diff: tach passes even without the entry), then commit.

## WHERE

- New: `src/mcp_coder/jenkins_operations/log_files.py`,
  `src/mcp_coder/jenkins_tools/__init__.py`,
  `src/mcp_coder/jenkins_tools/builds.py` (from `tools/jenkins_builds.py`),
  `src/mcp_coder/jenkins_tools/download_logs.py` (from `tools/jenkins_download_logs.py`),
  `src/mcp_coder/jenkins_tools/download_log.py` (from `tools/jenkins_download_log.py`)
- Launchers (rewritten): `tools/jenkins_builds.py`, `tools/jenkins_download_logs.py`,
  `tools/jenkins_download_log.py`
- Modified: `tools/jenkins_watch.py` (imports `make_client` from
  `mcp_coder.jenkins_tools.builds` — `tools/jenkins_builds.py` no longer has it),
  `tach.toml`, `.importlinter`, `vulture_whitelist.py`
- Tests: move (`mcp__mcp-workspace__move_file`) `tests/tools/test_jenkins_builds.py` →
  `tests/jenkins_tools/test_builds.py`, `test_jenkins_download_logs.py` →
  `test_download_logs.py`, `test_jenkins_download_log.py` → `test_download_log.py`;
  new `tests/jenkins_tools/__init__.py`, `tests/jenkins_tools/conftest.py`,
  `tests/jenkins_operations/test_log_files.py`, `tests/tools/test_jenkins_launchers.py`;
  modify `tests/tools/conftest.py`

## WHAT

```python
# jenkins_operations/log_files.py
INDEX_FILENAME = "index.csv"
INDEX_COLUMNS: tuple[str, ...] = (...)            # unchanged order
def assign_filenames(builds: list[BuildInfo]) -> list[str]: ...
def write_index(path: Path, builds: list[BuildInfo], filenames: list[str]) -> None: ...
def save_log(path: Path, text: str) -> None: ...

# jenkins_tools/builds.py — moved as is: parse_statuses, parse_pattern, positive_int,
# add_selection_args, resolve_job, make_client, format_table, main(argv=None) -> int
# jenkins_tools/download_logs.py — DEFAULT_STATUS, main(argv=None) -> int
# jenkins_tools/download_log.py — main(argv=None) -> int
```

Launcher (each of the three):

```python
#!/usr/bin/env python3
"""<first docstring line of the tool>. Code: mcp_coder.jenkins_tools.<mod>.

Usage:
    python tools/jenkins_<x>.py ...   # unchanged usage line
"""

import sys

from mcp_coder.jenkins_tools.<mod> import main

if __name__ == "__main__":
    sys.exit(main())
```

## HOW

- Move code one-to-one; sibling imports become `from .builds import ...`; drop the
  `# type: ignore[import-not-found]` / `# pylint: disable=import-error` comments.
  Module docstrings: drop "this script"; keep the description and the `Usage:` line.
- `assign_filenames`, `write_index`, `INDEX_*` move from the download tool to `log_files.py`
  (pure Jenkins: imports only `.builds.log_filename` and `.models.BuildInfo`).
- `save_log` writes byte-exact: `with path.open("w", encoding="utf-8", newline="") as f: f.write(text)`.
  Both download tools use it instead of `Path.write_text` (callers keep their `mkdir`).
  This fixes `\r\r\n` on Windows and keeps lone `\r`.
- Add `Returns:` sections where `DOC201` asks (e.g. `make_client`, `resolve_job`); no new
  per-file ignore.
- `tach.toml`: new module after `mcp_coder.services`:

  ```toml
  [[modules]]
  path = "mcp_coder.jenkins_tools"
  layer = "application"
  depends_on = [
      { path = "mcp_coder.jenkins_operations" },
      { path = "mcp_coder.workflow_utils" },
      { path = "mcp_coder.utils" },
      { path = "mcp_coder.config" },
      { path = "mcp_coder.mcp_workspace_git" },
      { path = "mcp_coder.mcp_workspace_github" },
  ]
  ```
  and `{ path = "mcp_coder.jenkins_tools" }` in the `tests` module's `depends_on`.
- `.importlinter`: `layered_architecture` line `mcp_coder.services | mcp_coder.checks | mcp_coder.jenkins_tools`;
  add `mcp_coder.jenkins_tools` to `toolkits_isolation` `source_modules`.
- `vulture_whitelist.py`: path comment `tests/tools/conftest.py` → `tests/jenkins_tools/conftest.py`
  for `fixture_client`.

## ALGORITHM

```
download_logs.main: parse args; client = make_client() or return 1
    builds = client.get_recent_builds(...); filenames = assign_filenames(builds)
    outdir.mkdir(parents=True, exist_ok=True)
    for build, name: save_log(outdir / name, client.get_console_output(...)); print(path)
    write_index(outdir / INDEX_FILENAME, builds, filenames); JenkinsError/OSError -> 1
```

## DATA

`save_log(p, "a\r\nb\rc\n")` → `p.read_bytes() == b"a\r\nb\rc\n"` on every OS.

## Tests (first)

- `tests/jenkins_tools/conftest.py`: the `client` fixture and `_FULL_CONFIG` (patches
  `mcp_coder.jenkins_operations.client.get_jenkins_config` / `.JenkinsClient` and
  `mcp_coder.utils.repo_config.load_config`), plus the re-exports
  `jenkins_client` / `jenkins_test_setup` from `tests.jenkins_operations.integration_fixtures`.
- Moved tests: `from mcp_coder.jenkins_tools import builds, download_logs, download_log`
  instead of `importlib.import_module`; `from tests.jenkins_tools.conftest import _FULL_CONFIG`;
  remove the `sys.path` insertion.
- New: a CRLF test in `test_download_logs.py` and `test_download_log.py` (console text
  `"a\r\nb\rc\n"` → identical bytes on disk).
- `tests/jenkins_operations/test_log_files.py`: `assign_filenames` (duplicates fall back),
  `write_index` columns, `save_log` bytes.
- `tests/tools/conftest.py`: keep only the `tools/` `sys.path` insertion (needed by
  `test_jenkins_watch_follow.py` and the watcher tests still in `tests/tools`); drop the
  module-level `jenkins_builds` import, the `client` fixture and `_FULL_CONFIG`; keep the
  integration-fixture re-exports only if a test left in `tests/tools` still uses them.
- `tests/tools/test_jenkins_launchers.py`, parametrized over
  `(script, module)` = builds, download_logs, download_log:
  `monkeypatch.setattr(importlib.import_module(module), "main", lambda *a, **k: 7)`, then
  `runpy.run_path(str(TOOLS_DIR / script), run_name="__main__")` raises `SystemExit` with code 7.
  `TOOLS_DIR = Path(__file__).resolve().parents[2] / "tools"`.

## Commit

`refactor(jenkins_tools): move build listing and log download into src`
