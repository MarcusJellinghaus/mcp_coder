# Summary — #1998: hide the budget during a rate-limit pause; slow the coordinator down on a low GitHub budget

## Goal

1. **Hub footer:** while the footer shows "GitHub paused until HH:MM", the budget segment is hidden and its per-resource lines move into the pause tooltip, so the footer no longer shows two contradicting facts.
2. **Coordinator:** `mcp-coder coordinator --all` (a new process every minute) remembers the GitHub budget and a rate-limit pause in a small state file and skips runs the same way the hub stretches its polls.

## Architectural / design changes

### Part 1 — footer (hub only)

- `render_rate_limit` returns `FooterItem | None`: `None` when `snapshot.paused_until` is set and `snapshot.config_error` is not. That is the same precedence `render_engine_state` uses, so exactly one of the two describes GitHub's state.
- New public helper `resource_lines(snapshot)` in `hub/core/footer/rate_limit.py` returns the per-resource tooltip lines (`core`, `graphql`). The budget segment and the pause tooltip in `footer/basic.py` both use it, so a missing or expired record reads "unknown" / "budget reset" in both. The pause tooltip leaves out the "polls every …" line.

### Part 2 — coordinator slowdown

- **Shared pure rules move down a layer.** `COUNTED_RESOURCES`, `_ratio`, `lowest_ratio` and `stretch_factor` move from `hub/core/rate_budget.py` to the new `workflow_utils/rate_budget.py`. The pause rules move there too: `as_utc` (from `hub/core/engine_actions.py`) and `RATE_LIMIT_PAUSE` (from `hub/core/engine_publish.py`), so the hub and the coordinator compute `paused_until` the same way without copies. `hub` and `workflows` are both allowed to import `workflow_utils`; `workflows` can't import `hub`. `RATE_LIMIT`, `snapshot_status`, `BudgetIntervalPolicy` and `utc_now` stay in the hub. No re-export.
- **New module `workflows/coordinator/run_budget.py`**, modelled on `repo_alerts.py`. It holds a tolerant JSON state file `<app data>/coordinator_budget.json` and has three functions and one record type:
  - `BudgetState(started_at, records, paused_until)`
  - `load_budget_state(path, now)`: a missing or broken file, or impossible times (start in the future, or a reset / `paused_until` more than 65 min ahead) → `None`, which means a normal run.
  - `skip_until(state, now)` → `(reason, next_run)` or `None`. This applies `stretch_factor` with the 30 s jitter allowance and the active `paused_until`.
  - `save_run_budget(path, *, started_at, seen, rate_limit, now)`: writes only if the run saw a `core` / `graphql` record or a rate limit. It reads the old file itself, keeps unexpired records of unseen resources, and keeps the later of the old active `paused_until` and the new one (`reset_at`, or now + 5 min). An `OSError` is only logged; the CLI also wraps the whole save in a broad `except`, so a failed save never changes the exit code or the original error.
- **CLI wiring stays thin** (`cli/commands/coordinator/commands.py`):
  - The skip check runs after the repo list is validated and before the Jenkins credentials are read. It applies only to `--all` without `--force-refresh`. A skipped run logs one OUTPUT line and exits 0.
  - A single `try / except Exception / finally` around `run_dispatch_cycle` records the rate limit (`as_rate_limit(exc)`) and saves for every `--all` run. The three existing handlers (`GitHubRateLimitError`, `ValueError`, `Exception`) are unchanged; all of them pass through this one point, so each rate-limit path supplies `paused_until`. Every GitHub call of a run happens inside `run_dispatch_cycle`, and the save runs after it returns, so after the dispatch lock is released.
  - `--repo` never reads or writes the file.
- `run_dispatch_cycle` is untouched, so the hub's Launch bot neither skips nor writes the file.

## Files

### Created

| Path | Purpose |
|------|---------|
| `src/mcp_coder/workflow_utils/rate_budget.py` | Pure budget rules shared by the hub and the coordinator |
| `src/mcp_coder/workflows/coordinator/run_budget.py` | State file: load, skip decision, save |
| `tests/workflow_utils/test_rate_budget.py` | Tier tests of the moved rules |
| `tests/workflows/coordinator/test_run_budget.py` | Unit tests of load / skip / save |
| `tests/cli/commands/coordinator/test_commands_budget.py` | CLI wiring tests (skip, save, `--repo`, `--force-refresh`, exit codes) |

### Modified

| Path | Change |
|------|--------|
| `src/mcp_coder/hub/core/footer/rate_limit.py` | `None` during a pause; `resource_lines` helper; imports from `workflow_utils.rate_budget` |
| `src/mcp_coder/hub/core/footer/basic.py` | Pause tooltip lists the resource lines |
| `src/mcp_coder/hub/core/rate_budget.py` | Pure rules removed; docstring |
| `src/mcp_coder/hub/core/sources/rate_limit.py` | Import from `workflow_utils.rate_budget` |
| `src/mcp_coder/hub/core/engine_actions.py` | `as_utc` moved out; import from `workflow_utils.rate_budget` |
| `src/mcp_coder/hub/core/engine_publish.py` | `RATE_LIMIT_PAUSE` moved out; imports from `workflow_utils.rate_budget` |
| `src/mcp_coder/cli/commands/coordinator/commands.py` | Skip check and save |
| `tests/hub/core/footer/test_rate_limit.py` | Adapt to `FooterItem \| None`; pause cases |
| `tests/hub/core/footer/test_basic.py` | Pause tooltip and config-error precedence |
| `tests/hub/core/test_rate_budget.py` | Tier tests moved out; imports |
| `tests/cli/commands/coordinator/conftest.py` | Autouse fixture: state file in `tmp_path`, `get_rate_limit_status` → `{}` |
| `docs/hub/data-inventory/snapshot-footer.md` | Footer behaviour during a pause; new home of `stretch_factor` |
| `docs/hub/data-model.md` | Store table §5.1: `coordinator_budget.json` |
| `docs/cli-reference.md` | `coordinator --all` slowdown (short) |
| `docs/coordinator-vscodeclaude.md` | "GitHub rate limits and caches": skip rules and skip line |
| `docs/repository-setup/jenkins.md` | Scheduled job: skipped runs, trade-off |
| `docs/architecture/architecture.md` | Coordinator job line: slows down on a low budget |

## Steps

1. Footer: hide the budget during a pause; resource lines in the pause tooltip.
2. Move the pure budget and pause rules to `workflow_utils/rate_budget.py`.
3. `workflows/coordinator/run_budget.py`: load, skip decision, save.
4. Wire the skip check and the save into `coordinator --all`.
5. Docs for the coordinator slowdown.
