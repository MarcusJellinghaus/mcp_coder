# Step 5 — Docs for the coordinator slowdown

## LLM prompt

> Read `pr_info/steps/summary.md` (Part 2) and this file. Implement step 5 only: update the docs listed below to describe what steps 3 and 4 built. Keep each addition short; describe behaviour, not code history. One commit.

## WHERE / WHAT

- `docs/coordinator-vscodeclaude.md`, section "GitHub rate limits and caches": add a bullet or short paragraph for `coordinator --all`.
  - The tier table: ≥ 50 % every minute, ≥ 20 % every 2 min, ≥ 5 % every 4 min, below 5 % not before the reset.
  - After a rate limit, no run before `paused_until` (the reset, or 5 min without one).
  - The skip line format; exit 0.
  - `--repo` and `--force-refresh` never skip.
  - The file `~/.mcp_coder/coordinator_budget.json`, per user and machine; a missing or broken file means a normal run.
  - Add it to the cache / state file table if that table lists app-data files.
- `docs/repository-setup/jenkins.md`: in the scheduled coordinator job context (near "The Coordinator Is Fail-Fast" or the dispatch-lock section), state the trade-off:
  - with a low budget a new issue waits up to about 3 min longer;
  - below 5 % it waits until the reset;
  - after a rate limit dispatch stops until `paused_until`;
  - each Jenkins agent keeps its own file.
- `docs/cli-reference.md`, `### coordinator`: one or two bullets saying that `--all` skips runs on a low GitHub budget or during a rate-limit pause, with a link to the section above. The file is at 745 lines: keep it at or below 750. If the bullets don't fit, shorten text nearby in the same section.
- `docs/architecture/architecture.md`, the line "A coordinator job runs `mcp-coder coordinator --all` every minute": add that it slows down on a low GitHub budget, as the hub does (shared rules in `workflow_utils/rate_budget.py`).
- `docs/hub/data-model.md` §5.1 store table: a row for `coordinator_budget.json` (app data), next to `coordinator_repo_alerts.json`.
  - Writer: CLI coordinator `--all` (start time, `core` / `graphql` records, `paused_until`).
  - Hub: none (the Launch bot neither reads nor writes it).
  - Notes: last writer wins, written after the dispatch lock is released; a missing, invalid or impossible file reads as absent.

## HOW

- Grep `docs/` for "every minute" and `coordinator --all` to find other statements the change makes wrong, and fix them.
- Run the file size check on the changed docs.

## ALGORITHM

none.

## DATA

none.

## TESTS

none (docs only). Slow / integration tests: none.
