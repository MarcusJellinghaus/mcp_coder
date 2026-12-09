# Summary — #1680: split the tests of `src/mcp_coder/jenkins_tools/watch.py`

Part of epic #1629 (split every file over 650 lines).

## Goal

Two test files of `watch.py` are over 650 lines:

| File | Lines now | Lines after |
|------|-----------|-------------|
| `tests/jenkins_tools/test_watch_epic_mode.py` | 707 | ~372 |
| `tests/jenkins_tools/test_watch_list.py` | 671 | ~544 |

Split them by pure move into two new sibling test files, so that every file ends up well below 650 lines.

## Rules

- Pure move: `.claude/knowledge_base/refactoring_principles.md` and
  `docs/processes-prompts/refactoring-guide.md`.
- Move whole top-level statements **by hand** (not `move_symbol`). Change nothing inside them.
- The only allowed edits besides the moved code:
  - import statements;
  - a module docstring for each new file;
  - dropping the `# --- main() with --issues ---` section comment.
- Cross-test-file imports bring in helpers and constants only, never a `test_*` function (pytest would collect it twice).
- Helpers stay where they are. Other test files already import them:
  - `test_watch_epic_polls.py` imports from `test_watch_epic_mode`;
  - `test_watch_prs.py` and `test_watch_epic_mode.py` import from `test_watch_list`.

## Architectural / design changes

- **Source code: none.** `src/mcp_coder/jenkins_tools/watch.py` (750 lines) stays unchanged — see "PR notes".
- **Test layout only.** The tests of the `jenkins_tools.watch*` modules stay as prefixed sibling files in `tests/jenkins_tools/`, by concern:
  - `test_watch_epic_mode.py` — epic-mode helpers (`run_epic`, `cache`, `sub`, …) and the **event** tests (your-turn, problem, stalled, heartbeat, waiting, jenkins-error).
  - `test_watch_epic_mode_candidates.py` (new) — epic-mode **candidates**: joining and leaving, rebuild, pattern change, done, `--since` in epic mode.
  - `test_watch_list.py` — list-mode (`--issues`) tests of `watch()` and their helpers.
  - `test_watch_cli_issues.py` (new) — `watch_cli.main()` with `--issues`. These tests call `watch_cli.main`, so they belong to `watch_cli`'s tests. They go in a new sibling instead of `test_watch_cli.py`, which keeps that file well below 650.
- No changes to `.importlinter`, `tach.toml`, `vulture_whitelist.py`, `.large-files-allowlist` or the docs.
- No patch targets change. The moved `monkeypatch.setattr(jenkins_watch, ...)` and `monkeypatch.setattr(watch_cli, ...)` calls target source modules, which do not move.

## Files

| Action | Path | Step |
|--------|------|------|
| create | `tests/jenkins_tools/test_watch_epic_mode_candidates.py` | 1 |
| modify | `tests/jenkins_tools/test_watch_epic_mode.py` (tail removed; no import edits) | 1 |
| create | `tests/jenkins_tools/test_watch_cli_issues.py` | 2 |
| modify | `tests/jenkins_tools/test_watch_list.py` (tail removed; `watch_cli` dropped from one import line) | 2 |
| unchanged | `src/mcp_coder/jenkins_tools/watch.py` | — |

No new folders or packages: `tests/jenkins_tools/__init__.py` already exists.

## Steps

1. `step_1.md` — split `test_watch_epic_mode.py` → `+ test_watch_epic_mode_candidates.py`. One commit.
2. `step_2.md` — split `test_watch_list.py` → `+ test_watch_cli_issues.py`, then the final checks. One commit.

Each step leaves the tests green.

**TDD note:** this is a pure move, so there are no new tests to write first. The moved tests are the safety net. Each step proves that nothing was lost:

- `--collect-only` item count before the move equals the count after it;
- the moved tests pass in their new files.

## Unit-test marker filter (used by both steps)

```python
markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"]
```

## PR notes (put in the PR description)

- **Why `watch.py` stays at 750 lines:** it is one ~600-line `watch()` whose nested closures share state. No part can be moved out without changing code, so there is no pure-move split. Splitting it needs a separate refactor issue before the next watcher change, as epic #1629 records under "Exceptions".
- **Test counts:** the same `--collect-only` item counts before and after the split (record the numbers from both steps).
