# Step 7 — Bot cycle warnings: lock held ≥ 5 min, waiting work > 10 min

See `pr_info/steps/summary.md` (row "Warnings").

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_7.md`).
> Implement step 7 only, test first: add `BotSummary.warning`, compute it after
> every bot cycle run (carry-over runs included) from the two rules below, log
> WARNING when a warning kind appears and INFO when it clears, and render it
> yellow in the bot footer. Extract `executors_idle` in
> `jenkins_operations/label_mismatch.py`. Run the checks from `.claude/CLAUDE.md`
> (incl. `run_lint_imports_check` and `run_tach_check` for the new
> `cycles.launch_bot` → `sources.jenkins` import) and commit once. If either
> import check rejects that import, write one line to `pr_info/.blocked.txt`
> and stop.

## WHERE

- `src/mcp_coder/jenkins_operations/label_mismatch.py`
- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/hub/core/footer/launch_bot.py`
- `tests/hub/core/cycles/test_launch_bot.py`, `tests/hub/core/footer/test_launch_bot.py`, `tests/jenkins_operations/test_label_mismatch.py`

## WHAT

```python
# label_mismatch.py
def executors_idle(executors: ExecutorSummary) -> bool:
    """Return True when no executor is fully busy and nothing is queued."""
# _wait_reason uses it for "waiting: nothing running or queued"

# launch_bot.py
LOCK_WARN_AFTER = timedelta(minutes=5)
WAITING_WARN_AFTER = timedelta(minutes=10)
WarningKind = Literal["lock", "waiting"]

BotSummary.warning: str | None = None

class LaunchBotCycle:
    self._warning_kind: WarningKind | None
    self._pickup_since: dict[IssueKey, datetime]
    def _with_warning(self, result: CycleResult, ctx: CycleContext, pending: bool, now: datetime) -> CycleResult: ...
    def _lock_warning(self, summary: BotSummary, pending: bool, now: datetime) -> str | None: ...
    def _waiting_warning(self, ctx: CycleContext, summary: BotSummary, now: datetime) -> str | None: ...
```

`_carry_over(ctx)` stays a module function; `run()` computes `pending` once, resets
`self._lock_since = None` on a carry-over without pending work, and passes every
result (dispatched or carried over) through `_with_warning`.

## ALGORITHM

```
_with_warning(result, ctx, pending, now):
  summary = BOT_SUMMARY value of result; if None: return result
  track pickup issues: started > 0 → clear; else keep first-seen times of open covered issues with a WORKFLOW_MAPPING label
    and ignore_reason(issue, ignore labels) is None — an ignore label or an open native blocker at a label that
    is not a promotion target makes the coordinator skip the issue on purpose, so it never counts as waiting
    (ignore labels: get_ignore_label_names(load_labels_config(get_labels_config_path())), loaded once per run)
  text, kind = lock rule, else waiting rule (None, None)
  if kind != self._warning_kind: logger.warning(text) if kind else logger.info("Launch bot warning cleared"); self._warning_kind = kind
  return result with BOT_SUMMARY = replace(summary, warning=text)

lock rule: kind == "lock_held" and pending and _lock_since and now - _lock_since >= 5 min →
  "Launch bot has not dispatched since HH:MM: the dispatch lock is held by coordinator (pid N).
   The scheduled coordinator job dispatches meanwhile; disable it to let the hub dispatch."
waiting rule: kind == "dispatched" and started == 0 and EXECUTORS fact value is not None
  and executors_idle(value.summary) and issues with now - first_seen > 10 min →
  "Launch bot started nothing for <keys> waiting > 10 min with nothing running or queued (last run: <outcome_line text>)"
```

`EXECUTORS` comes from `ctx.snapshot.global_facts` (`from ..sources.jenkins import EXECUTORS`).
`ignore_reason` from `mcp_coder.workflow_utils.issue_helpers`, `get_ignore_label_names` from `mcp_coder.config.label_config`.

## DATA

- Warning text with local `HH:MM` (`since.astimezone()`); `outcome_line` from step 6.
- Footer: `warning` set → `Attention.YELLOW`, tooltip = warning + blank line + existing tooltip.

## Tests (write first)

- `executors_idle`: busy = total → False; queued > 0 → False; else True; `_wait_reason` texts unchanged.
- lock: skips at t+0 / 1 / 3 / 7 min with pending work (patched `_now`, carry-over runs between) → one WARNING at ≥ 5 min, summary `warning` set; next dispatched run → INFO cleared, `warning is None`.
- lock without pending work: carry-over resets `since`, no WARNING.
- waiting: pickup issue pending 11 min, executors idle, last run 0 started → one WARNING naming the issue; executors busy or queued → none; a run starting builds → cleared.
- waiting, skipped on purpose: a pickup issue with an open native blocker (`ignore_reason` not None) waiting 11 min, executors idle, last run 0 started → no WARNING, `warning is None`, footer not yellow; same for an issue carrying an ignore label.
- footer: summary with `warning` → yellow item whose tooltip starts with the warning.
