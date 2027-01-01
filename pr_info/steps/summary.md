# Summary: no `stuck`, `waiting:` or `idle` from an outdated build list (#2051)

## Problem

Outside epic mode, `mcp-coder watch` compares a new label with a build list that may
date from before a sleep or a hung Jenkins poll. It then ends with a false `stuck`
or `idle`.

## Goal

- `stuck`, `waiting:`, the `status-10:pr-created` timer and `idle` are decided only
  from a fresh build list.
- A list that stays old is reported once, and once more when it is fresh again.
- Epic mode behaves as before.

## Architectural / design changes

- **One freshness rule for all modes.** `EpicWatch._listing_fresh` moves to
  `watch/state.py` as `listing_fresh(snapshot, now)`: Jenkins good, `BUILD_LIST`
  without error, `now - fetched_at <= LISTING_FRESH` (`fetched_at` is the start of
  the poll).
- **One gate for the non-epic modes**, in `Watch._results` (`step.py`):
  - list not fresh → the idle anchor is set to `now` (as while a build runs);
  - list not fresh → `_row_checks` is not called. It stays unchanged, so a skipped
    `stuck` cannot fall through to `waiting:`.
- **Report of an old list**: `WatchChecks._check_listing` plus two `WatchState`
  fields (old since when, line printed). `EpicWatch` overrides `_results`, so it
  never reaches it and needs no override.
- No new result, source, request, timer constant or class. `NOISE` in
  `utils/watch_follow.py` is unchanged.

Invariant: `LISTING_FRESH` (2 min) stays below `GRACE_MINUTES` (3 min), so a fresh
list is always newer than a label change that counts as a mismatch.

## New output lines

```
[HH:MM:SS] Jenkins build list is old: listed HH:MM:SS
[HH:MM:SS] Jenkins build list is fresh again: listed HH:MM:SS
```

The first prints `JENKINS_ERROR_WINDOW` (5 min) after the first step that saw the
old list, the second only after the first.

## Files

No new source or test files or folders.

| File | Change | Step |
|---|---|---|
| `src/mcp_coder/hub/core/watch/state.py` | `listing_fresh`; two `WatchState` fields | 1, 2 |
| `src/mcp_coder/hub/core/watch/epic_watch.py` | Use `listing_fresh`, remove the method | 1 |
| `src/mcp_coder/hub/core/watch/step.py` | Gate in `_results`; module docstring | 1, 2 |
| `src/mcp_coder/hub/core/watch/checks.py` | `_check_listing`; module docstring | 2 |
| `src/mcp_coder/hub/core/watch/options.py` | Constant docstrings | 1, 2 |
| `tests/hub/core/watch/harness.py` | `freeze_list` / `thaw_list` | 1 |
| `tests/hub/core/watch/test_scenarios_issue.py` | Scenarios | 1, 2 |
| `tests/hub/core/watch/test_scenarios_issues.py` | Scenario | 1 |
| `tests/hub/core/watch/test_scenarios_all.py` | Scenario | 1 |
| `tests/utils/test_watch_follow.py` | New lines are shown with `--important-only` | 2 |
| `docs/hub/watch-contract.md` | `--idle`, `LISTING_FRESH`, WX-49, line formats, WC-115 to WC-119 | 1, 2 |
| `docs/cli-reference.md` | `--idle` | 1 |
| `.claude/skills/jenkins_watch/SKILL.md` | The new lines | 2 |
| `.claude/skills/epic_run/watch_list_mode.md` | The new lines | 2 |

## Steps

1. [step_1.md](./step_1.md): share the freshness check and decide only from a fresh list.
2. [step_2.md](./step_2.md): report a list that stays old.
