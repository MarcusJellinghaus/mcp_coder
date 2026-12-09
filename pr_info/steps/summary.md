# Summary — #1682 Refactor: split `src/mcp_coder/jenkins_operations/client.py` (741 lines)

Part of epic #1629 (split all files over 650 lines). Lands before #1658.

## Goal

Move everything around `JenkinsClient` out of `client.py` so that every touched file is well below 650 lines. **Pure move: no behaviour change.** Splitting the `JenkinsClient` class itself is out of scope.

Rules: `.claude/knowledge_base/refactoring_principles.md` and `docs/processes-prompts/refactoring-guide.md`. The extra edits allowed by the issue are listed under "Allowed edits beyond a pure move" below.

## Architectural / design changes

Package `src/mcp_coder/jenkins_operations/`, before → after:

| Module | Before | After |
|--------|--------|-------|
| `client.py` | `JenkinsClient`, `JenkinsError`, `create_jenkins_client`, credentials code, message helpers (741 lines) | `logger`, `_T`, `JenkinsError`, `create_jenkins_client`, `JenkinsClient` (~590 lines) |
| `credentials.py` (new) | — | `get_jenkins_config`, `ENV_NAMES`, `JenkinsCredentialsError`, `get_jenkins_credentials`: Jenkins settings from the environment or the config file |
| `diagnostics.py` | probes and the 403/404 diagnosis (375) | + `AUTH_FAIL_RE`, `clean_jenkins_message`, `http_error_hint`: turning a python-jenkins message into one clean line (~420) |

- **Dependency direction (no cycles):** `client → credentials`, `client → diagnostics`, `credentials → utils.user_config`. Neither `credentials` nor `diagnostics` imports `client`.
- **Renames from private to public** (now used across modules): `_ENV_NAMES → ENV_NAMES`, `_AUTH_FAIL_RE → AUTH_FAIL_RE`, `_clean_jenkins_message → clean_jenkins_message`, `_http_error_hint → http_error_hint`.
- **`create_jenkins_client` stays in `client.py` on purpose:** tests replace `client.JenkinsClient` to intercept it. Moved to `credentials.py`, it would bind its own `JenkinsClient`, and those patches would silently replace nothing.
- **Loud failure of stale patches:** `client.py` must no longer import `get_jenkins_config` or `get_config_values`. A forgotten `client.get_jenkins_config` / `client.get_config_values` patch then fails with `AttributeError` instead of passing silently.
- **Package exports unchanged:** `jenkins_operations/__init__.py` still exports `JenkinsClient`, `JenkinsError` and the models. Only its docstring pointer changes.
- `.importlinter` / `tach.toml` need no changes: there are no internal layers in `jenkins_operations`, and `utils.user_config` is already allowed.

## Test layout after the split

| Test file | Content |
|-----------|---------|
| `tests/jenkins_operations/test_credentials.py` (renamed from `test_client_credentials.py`) | `TestGetJenkinsConfig` (from `test_client.py`), `TestGetJenkinsCredentials` |
| `tests/jenkins_operations/test_client.py` | gains `TestCreateJenkinsClient`, loses `TestGetJenkinsConfig` |
| `tests/jenkins_operations/conftest.py` | gains the `_config` helper (used by `test_client.py` and `test_credentials.py`) |
| `tests/jenkins_operations/test_diagnostics.py` | gains `TestHttpErrorHint` (from `test_client_errors.py`) |

Moved test classes keep their test count: `TestGetJenkinsConfig` 4, `TestGetJenkinsCredentials` 9 collected, `TestCreateJenkinsClient` 3, `TestHttpErrorHint` 2, **18 in total**. None of them carries a marker.

## How the moves are done (KISS)

- **Source symbols:** `mcp__mcp-tools-py__move_symbol` (dry run first), then `mcp__mcp-tools-py__rename_symbol` for the private → public renames. Fix-up from epic #1629's "Cross-cutting" note:
  - module-qualified call sites back to plain imports;
  - absolute imports → relative;
  - module docstring for the new module;
  - no `logger` import from `client` (`credentials.py` does not log, so it gets no logger).

  Comments directly above a moved statement are moved by hand if the tool leaves them behind.
- **Test classes and the `_config` helper are moved by hand,** as whole top-level statements. A dry run showed that `move_symbol` imports `_CLIENT` and `_config` back from the source test module into the destination. Cleaning that up is more work than the move itself.
- **Test file rename:** `mcp__mcp-workspace__move_file`, which keeps the git history.

## Allowed edits beyond a pure move (from the issue)

- The `Configuration:` block of `client.py`'s module docstring moves into the `credentials.py` module docstring.
- `jenkins_operations/__init__.py` docstring: "See client.py for configuration details" → "See credentials.py for configuration details".
- Module docstrings of `test_client.py`, `test_client_errors.py` and `test_credentials.py` are updated to describe their new contents.
- Patch-target constants:
  - In `test_credentials.py` and `tests/cli/commands/test_verify_jenkins.py`, `_CLIENT` becomes `_CREDENTIALS = "mcp_coder.jenkins_operations.credentials"`.
  - In `test_client.py`, the moved `TestCreateJenkinsClient` uses `_CLIENT` for `JenkinsClient` patches and `_CREDENTIALS` for `get_jenkins_config` patches.
- Stale names in docstrings and comments: the names are replaced, nothing else.

## Files created / modified

Created:
- `src/mcp_coder/jenkins_operations/credentials.py`
- `tests/jenkins_operations/test_credentials.py` (renamed from `tests/jenkins_operations/test_client_credentials.py`, which no longer exists afterwards)

Modified, source:
- `src/mcp_coder/jenkins_operations/client.py`
- `src/mcp_coder/jenkins_operations/diagnostics.py`
- `src/mcp_coder/jenkins_operations/__init__.py` (docstring only)
- `src/mcp_coder/cli/commands/verify_jenkins.py` (import only)
- `src/mcp_coder/cli/commands/coordinator/commands.py` (import only)
- `src/mcp_coder/workflows/coordinator/dry_run.py` (import only)

Modified, tests:
- `tests/jenkins_operations/test_client.py`
- `tests/jenkins_operations/test_client_errors.py`
- `tests/jenkins_operations/test_diagnostics.py`
- `tests/jenkins_operations/conftest.py`
- `tests/cli/commands/test_verify_jenkins.py`
- `tests/jenkins_tools/conftest.py`
- `tests/jenkins_tools/test_builds.py`
- `tests/jenkins_tools/test_download_log.py`
- `tests/jenkins_tools/test_download_logs.py`
- `tests/jenkins_tools/test_watch_cli.py`

Not touched: `.importlinter`, `tach.toml`, `vulture_whitelist.py`, `.large-files-allowlist`, and `docs/` (the `client.py:<line>` citations in `docs/hub/data-inventory/jenkins.md` are dated snapshots and stay as they are).

## Steps

1. `step_1.md`: message helpers → `diagnostics.py`, plus `TestHttpErrorHint` → `test_diagnostics.py`.
2. `step_2.md`: credentials → new `credentials.py`, the test-file rename and class moves, the 21 patch targets, and the final verification.

TDD note: this is a pure move, so no new tests are written. In each step the moved tests are the specification. They must pass unchanged, apart from imports, patch targets and the renamed names.

## Acceptance criteria (from the issue)

- `check_file_size(max_lines=650)` passes for:
  - `src/mcp_coder/jenkins_operations/client.py`, `credentials.py`, `diagnostics.py`;
  - `tests/jenkins_operations/test_client.py`, `test_credentials.py`, `test_client_errors.py`, `test_diagnostics.py`, `conftest.py`.
- `tests/jenkins_operations/test_client_credentials.py` no longer exists.
- The compact diff (`mcp__mcp-workspace__git` diff, compact) shows only moves, imports and allowed edits.
- No test lost: the 18 moved tests are still collected, and markers are kept.
- mypy, ruff, pytest (unit), pylint, vulture, lint-imports and tach pass.
