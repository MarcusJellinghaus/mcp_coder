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
    def _usable_repos(self, repos, settings: Settings) -> tuple[list[RepoName], tuple[tuple[str, str], ...]]: ...
        # a failing repo goes to ``skipped`` only when ``repos.<name>.bot: true`` is saved
        # (Settings.saved); otherwise it is left out quietly — its Bot checkbox shows unticked
    def _log_outcome(self, summary: BotSummary) -> None: ...
    def _dispatch_once(self, ctx: CycleContext, now: datetime) -> CycleResult: ...
```

Remove `_log_lock_skip`, `_log_skip_line`, `_log_error`. In `_usable_repos`, once per (repo, error): WARNING `bot skips …` for an explicit-`true` repo (counted), INFO `bot leaves out …` for a default-on repo (not counted). Keep the WARNING in `_summary`.

## ALGORITHM

```
_dispatch_once(ctx, now):
  names, skipped = _usable_repos(ctx.repos, ctx.settings)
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
- skipped: one repo failing `bot_config_error` (patch it) with `repos.bad.bot: true` saved + one usable → `summary.skipped == (("bad", "<msg>"),)`, one WARNING, dispatch called with the usable one only.
- not skipped: the same failing repo (broken executor section, `executor_job_path` set) with default settings → `summary.skipped == ()`, no WARNING (one INFO), dispatch called with the usable one only; with `repos.bad.bot: false` saved it never reaches the cycle (`cycle_repos`) and is not counted either.
- lock: two lock-skipped runs → same `since` (first run's time), `pid` from `outcome.holder`; a dispatched run resets `since`.
- footer: texts and tooltips for lock with / without pid, skipped 1 / 2 repos, `no_repos` tooltip names `hub-launch.log`.
