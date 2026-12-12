# Summary — #1781 Refactor: split `workflows/vscodeclaude/cycle.py` (687 lines)

Part of epic #1629 (split every file over 650 lines). Pure move: no behaviour change.
Rules: `.claude/knowledge_base/refactoring_principles.md`, `docs/processes-prompts/refactoring-guide.md`.

## Goal

`src/mcp_coder/workflows/vscodeclaude/cycle.py` drops from 687 to ~592 lines by moving
`build_cached_issues_by_repo` into its own module. Its 8 tests move with it.

## Architectural / design changes

- **New module `vscodeclaude/issue_cache.py`** owns the issue-cache builder
  (`build_cached_issues_by_repo`). It has its own module docstring and
  `logger = logging.getLogger(__name__)`. The name matches its main consumer,
  the hub source `hub/core/sources/issue_cache.py`.
- **`cycle.py` keeps the launch cycle and status collection** (`run_launch_cycle`,
  `collect_status`, `StatusData`, `rate_limit_or_raise` and private helpers). It
  imports the builder **name-bound**: `from .issue_cache import build_cached_issues_by_repo`.
  `run_launch_cycle` and `collect_status` still look the name up in `cycle`, so the
  ~20 existing `mcp_coder.workflows.vscodeclaude.cycle.build_cached_issues_by_repo`
  patches keep working unchanged. Call sites stay plain names (no
  `issue_cache.build_cached_issues_by_repo(...)` qualification).
- **Dependency direction (no cycle):** `issue_cache` → `.config`, `.types` (+ shared
  utils); `cycle` → `issue_cache`. Both stay in the `workflows.vscodeclaude` package, so
  no `.importlinter` / `tach.toml` / `vulture_whitelist.py` change.
- **Logger name of the "Failed to build cache for …" warning** changes from
  `mcp_coder.workflows.vscodeclaude.cycle` to `mcp_coder.workflows.vscodeclaude.issue_cache`.
  Nothing filters on it (`BOT_QUIET_LOGGERS`, `log_handlers`, `tools/` checked); only the
  `warn_once.py` docstring and the `CYCLE_LOGGER` test constant name it.
- **Public API unchanged:** `vscodeclaude/__init__.py` keeps `build_cached_issues_by_repo`
  in `__all__`; only its import source changes.

## Files

### Created
- `src/mcp_coder/workflows/vscodeclaude/issue_cache.py` (~110 lines)
- `tests/workflows/vscodeclaude/test_issue_cache.py` (~140 lines)

### Modified
- `src/mcp_coder/workflows/vscodeclaude/cycle.py` — function and its now-unused imports removed, name-bound import added, docstring
- `src/mcp_coder/workflows/vscodeclaude/__init__.py` — split the `.cycle` import block
- `src/mcp_coder/hub/core/sources/issue_cache.py` — import from `vscodeclaude.issue_cache`
- `src/mcp_coder/hub/core/warn_once.py` — docstring logger name
- `tests/workflows/vscodeclaude/test_cycle.py` — three test classes and one import removed, docstring
- `tests/hub/core/test_warn_once.py` — `CYCLE_LOGGER` constant

### Explicitly unchanged
- `session_restart._build_cached_issues_by_repo` (different private function) and its patches
- All `vscodeclaude.cycle.*` patch strings outside the three moved test classes
- `test_cycle_audit.py`, `test_cycle_hub.py`, `test_cycle_outcomes.py`, `tests/hub/core/sources/test_issue_cache.py`, coordinator `conftest.py`
- `.importlinter`, `tach.toml`, `vulture_whitelist.py`, docs

## Steps

One step: the source move and the test move must land together. After a source-only
move, `monkeypatch.setattr(f"{_MOD}.IssueManager", ...)` fails and the
`load_repo_config` patch silently patches nothing.

- [Step 1](./step_1.md) — move `build_cached_issues_by_repo` and its tests to `issue_cache`
