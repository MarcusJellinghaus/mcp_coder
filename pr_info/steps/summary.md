# Summary — #1733 feat(hub): Help → About dialog with version and environment; log both at startup

## Goal

Make the running hub build and its environment visible:

- **Help → About…** — read-only dialog with a *Version* and an *Environment* section and a **Copy** button (plain text to the clipboard).
- **Two INFO lines in `hub.log`** once per `run_hub` call:
  - `mcp-coder hub <version> (Python <x.y.z>, Qt <x.y.z>)`
  - `environment: <sys.prefix>, mcp-coder <install>`
- Window title stays `mcp-coder hub`.

## Architectural / design changes

| Change | Where | Notes |
|---|---|---|
| New Qt-free text builder | `hub/core/about.py` | One function `build_about(pyside_version, qt_version, *, version, distributions, environ, head_sha) -> AboutInfo`; real lookups are the defaults, tests inject fakes. Never raises: every failed lookup renders `unknown`. |
| Install kind from `direct_url.json` | `hub/core/about.py` | Scans `importlib.metadata.distributions(name="mcp-coder")` for the first entry with `direct_url.json`: `dir_info.editable` → editable; `vcs_info` → git; none → installed (PyPI / wheel); unparseable → unknown. |
| Install path without importing the root package | `hub/core/about.py` | `importlib.util.find_spec("mcp_coder").origin` → `parent.parent` (`<checkout>/src` for editable). Equivalent to `Path(mcp_coder.__file__).parent.parent`, but `import mcp_coder` from the hub would break tach (no root entry in the hub's `depends_on`). |
| Checkout HEAD for editable installs | `hub/core/about.py` | `get_latest_commit_sha(<install path>.parent)` via the `mcp_coder.mcp_workspace_git` shim, read each time (startup, each About click); failure → `unknown`. |
| New tach dependency | `tach.toml` | `mcp_coder.hub` gains `{ path = "mcp_coder.mcp_workspace_git" }`. |
| Qt versions stay in the UI | `hub/ui/window_chrome.py` `current_about()` | Reads `PySide6.__version__` and `QtCore.qVersion()` and calls `build_about`; used by both the About entry and `run_hub`. Keeps `hub_core_ui_free` intact; avoids `importlib.metadata.version("PySide6")`, which fails with only `PySide6-Essentials`. |
| Optional Copy button | `hub/ui/text_dialog.py` | `show_text_dialog(..., *, copy=False)`; Verify dialog unchanged. |
| Help menu | `hub/ui/window_chrome.py` `_build_help_menu` | **About…** after Legend; Help stays the last menu. |
| Startup log | `hub/ui/app.py` `run_hub` | Right after `_apply_saved_log_level(engine)`, so the lines reach `hub.log` and the log dock. A saved `log.level` of WARNING / ERROR suppresses them (accepted). |

Shared rendering: the install text is built once and used by both the dialog and the second log line:

- `editable → <path> (HEAD <sha9|unknown>)`
- `installed (git <sha9|unknown>) → <path>`
- `installed → <path>`
- `unknown → <path>`

Commit for git installs: `vcs_info.commit_id[:9]`, else the `+g<sha>` of the version string. Version commit parsing: text after `+g` up to the first `.`; no `+g` → no commit.

Out of scope: update checks, version in title or footer.

## Files

Created:

- `src/mcp_coder/hub/core/about.py`
- `tests/hub/core/test_about.py`

Modified:

- `tach.toml` — hub `depends_on` += `mcp_coder.mcp_workspace_git`
- `src/mcp_coder/hub/ui/text_dialog.py` — `copy` keyword
- `src/mcp_coder/hub/ui/window_chrome.py` — `current_about()`, Help → About…, `show_about()`
- `src/mcp_coder/hub/ui/app.py` — two startup log lines
- `tests/hub/ui/test_text_dialog.py` — Copy button tests
- `tests/hub/ui/test_window_chrome.py` — About entry test
- `tests/hub/ui/test_app.py` — startup lines test
- `docs/hub/architecture.md` — §2 Where things go: one line on the `hub` → `mcp_workspace_git` dependency (checkout HEAD for Help → About); §6 Logging: one bullet on the startup lines

## Steps

1. [step_1.md](step_1.md) — `hub/core/about.py` text builder + unit tests + tach entry.
2. [step_2.md](step_2.md) — optional Copy button in `show_text_dialog`.
3. [step_3.md](step_3.md) — Help → About… (`current_about`, `show_about`).
4. [step_4.md](step_4.md) — startup log lines in `run_hub` + architecture doc bullet.
