# Step 6 — Bot cycle: one outcome line, skipped repos, lock pid / since

See `pr_info/steps/summary.md` (rows "Bot outcome line", "Bot repo set", "see hub.log texts").

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`).
> Implement step 6 only, test first: in `hub/core/cycles/launch_bot.py`
> replace `_log_skip_line` / `_log_error` with one change-only outcome line,
> add `BotSummary.skipped`, `pid` and `since`, and render them in
> `hub/core/footer/launch_bot.py`. Run the checks from `.claude/CLAUDE.md` and
> commit once.

## WHERE

- `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/hub/core/footer/launch_bot.py`
- `tests/hub/core/cycles/test_launch_bot.py`, `tests/hub/core/footer/test_launch_bot.py`

## WHAT

```python
@dataclass(frozen=True)
class BotSummary:
    kind: BotKind
    started: int = 0
    failed: bool = False
    stopped: bool = False
    detail: str = ""
    skipped: tuple[tuple[str, str], ...] = ()   # (repo, config error) of this run
    pid: int | None = None                      # lock holder pid (lock_held)
    since: datetime | None = None               # first lock-skipped run in a row (lock_held)

def outcome_line(summary: BotSummary) -> tuple[int, str]:
    """Return (level, text): started N / 0 started [, failed][, stopped] / lock held by X /
    rate limited / no usable repo (INFO); failed: <detail> (WARNING)."""

class LaunchBotCycle:
    self._outcome: str | None        # last logged outcome text (replaces _skip_line/_error_line)
    self._lock_since: datetime | None
    def _usable_repos(self, repos) -> tuple[list[RepoName], tuple[tuple[str, str], ...]]: ...
        # every repo of ``repos`` failing ``bot_config_problem`` goes to ``skipped``
    def _log_outcome(self, summary: BotSummary) -> None: ...
    def _dispatch_once(self, ctx: CycleContext, now: datetime) -> CycleResult: ...
```

Remove `_log_lock_skip`, `_log_skip_line`, `_log_error`. `_usable_repos` needs no settings: `cycle_repos` (step 2) has already removed every repo with an explicit `false` and every repo without `executor_job_path` unless `bot: true` is saved. So every failing repo it still sees is counted in `skipped` and logged once per (repo, error) as WARNING `bot skips …`. That covers an invalid executor section under default settings and a no-job-path repo with `bot: true` saved. Keep the WARNING in `_summary`.

## ALGORITHM

```
_dispatch_once(ctx, now):
  names, skipped = _usable_repos(ctx.repos)
  if not names: summary = BotSummary("no_repos")
  else: dispatch as today; lock_skipped → holder = outcome.holder;
        self._lock_since = self._lock_since or now
        summary = BotSummary("lock_held", detail=owner, pid=holder.pid if holder else None, since=self._lock_since)
  summary = replace(summary, skipped=skipped); self._log_outcome(summary)
_update_backoff: non-lock kind → also self._lock_since = None
_log_outcome: level, text = outcome_line(s); if text != self._outcome: logger.log(level, text); self._outcome = text
```

## Footer (`footer/launch_bot.py`)

- `lock_held`: `lock held by coordinator (pid N) since HH:MM` (pid / since parts only when known; `hhmm` from `footer/base`).
- `skipped`: append ` · N repo(s) skipped (config)`; tooltip gets one `repo: reason` line per skipped repo.
- `no_repos` tooltip: `… — see hub-launch.log.` The "Failed: … see hub.log" line stays.

## DATA

- The outcome line carries no pid, so a new coordinator pid every minute logs nothing new.

## Tests (write first)

- outcome line: two runs with `0 started` log once; `0 started` → `lock held by coordinator` → `started 2` logs three lines; `failed: …` at WARNING; the lines `dispatch lock free again` / `bot cycle running again` no longer appear (update the existing tests that asserted them).
- skipped, explicit: a no-job-path repo (patch `bot_config_problem`) with `repos.bad.bot: true` saved + one usable → `summary.skipped == (("bad", "<msg>"),)`, one WARNING, dispatch called with the usable one only.
- skipped, default: a repo with an invalid executor section (`executor_job_path` set, `bot_config_problem` → `no_job_path=False`) with default settings + one usable → `summary.skipped == (("bad", "<msg>"),)`, one WARNING `bot skips bad: …` (not repeated on the next run), dispatch called with the usable one only.
- excluded: the same invalid-section repo with `repos.bad.bot: false` saved → not in `cycle_repos`, so `summary.skipped == ()` and no WARNING; a no-job-path repo with default settings → likewise not counted, no WARNING.
- lock: two lock-skipped runs → same `since` (first run's time), `pid` from `outcome.holder`; a dispatched run resets `since`.
- footer: texts and tooltips for lock with / without pid, skipped 1 / 2 repos, `no_repos` tooltip names `hub-launch.log`.
