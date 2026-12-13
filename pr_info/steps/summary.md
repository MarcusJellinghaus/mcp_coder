# Summary — #1805 fix(hub): status-10 Next Action from PR health, hand-to-bot actions, recheck after merge

## Goal

At status-10 (PR created) the hub already assesses the PR (CI, conflict, review
feedback, alerts) but:

- the Next Action always says `waiting for merge`;
- the row claims "the coordinator escalates it automatically" even when Launch
  bot is off for the repo;
- the user cannot hand the problem to the bot from the hub;
- after a hub merge, other PRs of the repo show a new conflict only after 2–5 min.

This change makes the status-10 Next Action follow the coordinator's
`escalation_target`, colours the row by the Launch-bot state, adds one
right-click entry per escalation target, forces a PR re-check after a merge,
and re-checks an `unknown` mergeable state after ~20 s (3 times at most).

## Architectural / design changes

1. **`PrCell` carries the escalation decision and the Launch-bot state.**
   `PrCell` (`hub/core/assess/pr_cell.py`) gains `mergeable_state`,
   `escalation_target` (from `workflows/pr_health/assess.escalation_target`, the
   coordinator's own function) and `bot_on` (repo in
   `cycle_repos("bot", …)`). These fields are computed once, in the `pr_cell`
   contributor (order 110). Every later consumer reads them from the cell:
   - `attention` contributor (120) — yellow vs. red;
   - `next_action` contributor (330) — the status-10 text;
   - the new hand-to-bot actions — `applies` / `confirm` only get the `RowView`.
   No consumer matches flag texts and the hub never picks a different label
   than the coordinator would.

2. **Status-10 Next Action branch** in `hub/core/assess/next_action.py`
   (`_pr_created_action`), placed after the `held` check, so live sessions and
   held rows keep their texts and all other statuses are untouched.

3. **Attention colour depends on Launch bot.** The existing yellow rule in
   `hub/core/assess/attention.py` becomes an if/else on `PrCell.bot_on`:
   on → yellow "… — the coordinator escalates it automatically";
   off → red "… — Launch bot is off". Colour lives only in `attention.py`.

4. **Hand-to-bot actions reuse the coordinator.** New module
   `hub/core/actions/hand_to_bot.py` builds three `Action`s from one table. The
   label write is **not** new code: it calls
   `workflows/pr_health/checks.check_pr_health` for the one re-read issue,
   inside the shared dispatch lock
   (`workflows/coordinator/dispatch_lock.dispatch_lock`), so the hub and the
   coordinator never write concurrently. The errors the issue lists
   (`DispatchLockError`, `GitHubRateLimitError`; `check_pr_health` handles
   branch-lookup errors itself and returns `{}`) become
   `ok=False` in the action; any other exception is left to
   `ActionRunner._run`, which also turns it into `ok=False`.

5. **Post-merge recheck via the existing force mechanism.**
   `hub/core/actions/merge.py` adds `ActionResult.force = {"pr_health": keys}`
   (active issue rows of the same repo with a PR number) on every merged path.
   A forced key with a known PR makes `PullRequestCache` fetch a fresh open-PR
   snapshot (new base tip) — existing behaviour, no new plumbing.

6. **Sources may have `wake_at()`, like cycles.** The `getattr(item, "wake_at")`
   helper moves from `engine_cycles.py` to `scheduler.py` (`wake_time`) and is
   shared. `SourceRunner.due_locked` passes `wakes=` to `scheduler.due`, and
   ignores a wake while the budget stretch is active (current interval `None`
   or longer than the source's own `interval`). Not added to the `FactSource`
   protocol (optional, as for cycles).

7. **`unknown` mergeable state is re-checked fast.** `PrHealthSource`
   (`hub/core/sources/pr_health.py`) gets `UNKNOWN_RECHECK = 20 s` and
   `UNKNOWN_RETRIES = 3`, an `unknown_streak` counter on `_Entry` and
   `_PrEntry`, and one shared helper `_next_due(...)` for issue rows and PR
   rows. `wake_at()` returns an attribute computed at the end of `poll`
   (never iterates the memory dicts from the tick thread). `RECHECK` stays 2 min.

## Decisions

| Topic | Decision |
|---|---|
| Launch-bot-off texts | `resolve merge conflict — Launch bot is off`, `fix failing CI — Launch bot is off` (no "bot will" while the bot is off). |
| `review follow-up needed` (91) | Same text and red, Launch bot on or off. |
| `unknown` recheck | 20 s, 3 retries, then `RECHECK`; counter on the entries. |
| Hand-to-bot pool | `long_running=True`. |
| Post-merge force | Every active issue row with a PR number in the repo (not-final entries would otherwise be served from memory until due). |
| Hand-to-bot errors | Catch only `DispatchLockError` and `GitHubRateLimitError` around lock + re-read + `check_pr_health`; message `hand to bot failed: <exc>`. `check_pr_health` handles `BranchLookupError`, `ValueError` and `GithubException` itself and returns `{}` ("nothing escalated — see hub.log"). Every other exception, including other branch-lookup errors, deliberately propagates to `ActionRunner._run` (`ok=False`, `action_error`). |
| Rows at status-99f, PR rows without issue, new flags, update branch | Out of scope (#1809, #1806, #1811, #1814). |

## Files

### Created

- `src/mcp_coder/hub/core/actions/hand_to_bot.py`
- `tests/hub/core/actions/test_hand_to_bot.py`
- `tests/hub/core/test_engine_sources_wake.py`
- `tests/hub/core/sources/test_pr_health_unknown_recheck.py`

### Modified

- `src/mcp_coder/hub/core/assess/pr_cell.py` — new `PrCell` fields
- `src/mcp_coder/hub/core/pr_rows.py` — `mergeable_state` on PR-row cells
- `src/mcp_coder/hub/core/assess/next_action.py` — status-10 branch
- `src/mcp_coder/hub/core/assess/attention.py` — yellow/red by `bot_on`
- `src/mcp_coder/hub/core/actions/__init__.py` — register hand-to-bot actions
- `src/mcp_coder/hub/core/actions/merge.py` — post-merge force
- `src/mcp_coder/hub/core/scheduler.py` — shared `wake_time`
- `src/mcp_coder/hub/core/engine_cycles.py` — use `wake_time`
- `src/mcp_coder/hub/core/engine_sources.py` — `due_locked` passes wakes
- `src/mcp_coder/hub/core/sources/pr_health.py` — unknown streak, `wake_at`
- Tests: `tests/hub/core/assess/test_pr_cell.py`, `tests/hub/core/test_pr_rows.py`,
  `tests/hub/core/assess/test_next_action_status.py`,
  `tests/hub/core/assess/test_attention.py`, `tests/hub/test_real_data_probe.py`,
  `tests/hub/core/actions/test_merge.py`, `tests/hub/core/test_scheduler.py`
- Docs: `docs/hub/data-model.md`, `docs/hub/requirements.md`,
  `docs/hub/data-inventory/row-view.md`, `docs/hub/data-inventory/session.md`,
  `docs/hub/data-inventory/pr.md`,
  `docs/hub/data-inventory/hub-memory-and-settings.md`

## Steps

1. `PrCell` fields: `mergeable_state`, `escalation_target`, `bot_on`.
2. Status-10 Next Action and Launch-bot-dependent attention.
3. Hand-to-bot right-click actions.
4. Post-merge `pr_health` force.
5. Optional `wake_at()` for sources in the scheduler.
6. `PrHealthSource`: fast `unknown` recheck with retry cap and `wake_at()`.
