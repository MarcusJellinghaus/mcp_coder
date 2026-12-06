# review-implementation review log 1

## Round 1 — 2026-12-07

**Findings**:

tests/hub/ui/test_scale.py:53 — high — `_timing_checked()` skips every time-bound assertion whenever `PYTEST_XDIST_WORKER` is set. `pyproject.toml` addopts contain `-n auto`, and the CI integration-tests step doesn't override that, so CI never checks the publish, model-update or sort bound. This misses the acceptance criterion "each stay under 1 s in CI". The module docstring at test_scale.py:5 says "CI runs this marker serially", which is false.
tests/hub/ui/test_scale.py:38 — medium — `COVERAGE_BOUND_SECONDS = 2.0` raises the bound to 2 s under `--cov`, which is how CI runs it. The issue fixes a coarse < 1 s bound for each phase in CI. Changing the bound is a decision for the issue owner, and the implementation-failure comments on #1571 already ask for it; it shouldn't be changed silently in a test.
src/mcp_coder/hub/ui/main_window.py:289 — medium — `row_menu` creates `QMenu(self)` on every right-click and never deletes it. Each menu, its QActions and the `partial`s holding a `RowView` pile up for the life of the hub, which is a long-running process. Delete the menu after `exec` (`deleteLater`, or `WA_DeleteOnClose`).
src/mcp_coder/hub/ui/main_window.py:331 — medium — `_header_menu` has the same leak: a `QMenu(self)` per header right-click that is never deleted.
src/mcp_coder/hub/ui/repo_dialog.py:161 — low — `UI_ACTIONS` handlers run for every result, `ok=False` included. A failed `repos` result (e.g. "hub is stopping", or an exception from `run`) has no payload, so `open_repo_dialog` raises `TypeError` inside the bridge's Qt slot. It should return quietly when `not result.ok`.
src/mcp_coder/hub/ui/desktop.py:37 — low — the `open_config` handler ignores `result.ok`, so it opens the config file even when the core action failed (e.g. "hub is stopping").
src/mcp_coder/hub/ui/app.py:47 — low — if `HubMainWindow(...)` or `engine.start()` raises before `app.exec()`, the engine is never stopped. Its resources stay open, including the single-instance lock, which matters for in-process callers and tests. Wrap that part in a `try` that calls `engine.stop()` on failure.
src/mcp_coder/hub/ui/text_dialog.py:29 — low — the parentless-dialog keep-alive list and its release slot repeat the same code in `repo_dialog.py:47` (`_parentless` / `_forget`). Share one helper (DRY).

**Decisions**:

tasks

- tests/hub/ui/test_scale.py:53 and CI config: make CI actually assert the scale-test time bounds. Add a dedicated CI step, or change the existing integration step, so the scale-test marker runs serially (`-n 0` / `-p no:xdist`). Keep the `_timing_checked()` skip only for local xdist runs, and make the module docstring at test_scale.py:5 match what CI really does.
- tests/hub/ui/test_scale.py:38: remove `COVERAGE_BOUND_SECONDS = 2.0` and the 2 s relaxation under coverage. Run the scale-test CI step without coverage (`--no-cov`) so every phase (publish, model update, sort) is checked against the issue's < 1 s bound.
- src/mcp_coder/hub/ui/main_window.py:289: in `row_menu`, delete the per-right-click `QMenu(self)` after `exec` (call `menu.deleteLater()` or set `WA_DeleteOnClose`) so the menus, their QActions and the `partial`s holding a `RowView` don't pile up. Add a test that the menu is deleted after use.
- src/mcp_coder/hub/ui/main_window.py:331: apply the same fix to `_header_menu`: delete the per-header-right-click `QMenu(self)` after `exec`.
- src/mcp_coder/hub/ui/repo_dialog.py:161: in the `UI_ACTIONS` handler for `repos`, return quietly when `not result.ok` instead of calling `open_repo_dialog` with no payload, which raises `TypeError` in the bridge slot. Add a test with a failed result.
- src/mcp_coder/hub/ui/desktop.py:37: make the `open_config` handler return without opening the file when `not result.ok`. Add a test with a failed result.
- src/mcp_coder/hub/ui/app.py:47: wrap `HubMainWindow(...)` construction and `engine.start()` (everything before `app.exec()`) in a `try` that calls `engine.stop()` and re-raises on failure, so the single-instance lock and other engine resources are released. Add a test that `engine.stop()` runs when window construction raises.
- src/mcp_coder/hub/ui/text_dialog.py:29 and src/mcp_coder/hub/ui/repo_dialog.py:47: move the shared parentless-dialog keep-alive list and its release slot (`_parentless` / `_forget`) into one helper, and use it from both modules.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-07

**Findings**:

.github/workflows/ci.yml:347 — low — The new "Run hub scale test" step runs before "Upload coverage data" and has no `if: always()` on the upload. A timing failure in the scale test (bound 1 s; the issue comments measured publish at 0.6–0.7 s without coverage) would skip uploading `.coverage.integration`, so the downstream coverage job fails as well. Move the scale step after the upload, or add `if: always()` to the upload.

**Decisions**:

tasks

- .github/workflows/ci.yml:347: make sure a failing "Run hub scale test" step can't stop `.coverage.integration` from being uploaded. Move the scale-test step after the "Upload coverage data" step, or add `if: always()` to the upload step, so a scale-test failure doesn't also break the downstream coverage job.

**Changes**:

applied
applied

## Round 3 — 2026-12-07

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
