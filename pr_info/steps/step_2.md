# Step 2 — `LaunchBotCycle` core: repos, dispatch call, errors, summary

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only.
> Write the tests first, then the code. Run pylint, mypy, lint-imports, the fast
> pytest set; format; one commit. Do not touch `hub/core/engine.py` or
> `workflows/coordinator/*`.

## Precondition

`run_dispatch_cycle` in `src/mcp_coder/workflows/coordinator/cycle.py` must accept
the keyword arguments `stop`, `records` and `owner`, and `DispatchCycleResult` must
have `lock_skipped` and `holder`. If not, write one line to `pr_info/.blocked.txt`
and stop.

## WHERE

- new `src/mcp_coder/hub/core/cycles/launch_bot.py`
- `src/mcp_coder/hub/core/cycles/__init__.py`
- `tests/hub/conftest.py` (guard fixture)
- new `tests/hub/core/cycles/test_launch_bot.py`

## WHAT

```python
logger = logging.getLogger("mcp_coder.hub.bot")

CYCLE_NAME = "launch_bot"
BOT_SUMMARY: PartKey[str] = PartKey("bot_summary")

DispatchFn = Callable[..., DispatchCycleResult]
ClientFactory = Callable[[], JenkinsClient]

def bot_config_error(repo: RepoName) -> str | None:
    """Return why the repo can't be dispatched (missing executor settings, invalid config)."""

class LaunchBotCycle:
    name = CYCLE_NAME
    cost: Cost = "github"
    interval = timedelta(minutes=1)   # scheduled job: cron('* * * * *')
    toggle: Toggle = "bot"

    def __init__(self, dispatch: DispatchFn, client_factory: ClientFactory) -> None:
        self._dispatch = dispatch
        self._client_factory = client_factory
        self._warned: set[tuple[RepoName, str]] = set()   # warn once per hub run
        self._skip_line: str | None = None                # last lock-skip line
        self._error_line: str | None = None               # last handled-error line

    def run(self, ctx: CycleContext) -> CycleResult: ...
    def _usable_repos(self, repos: tuple[RepoName, ...]) -> list[RepoName]: ...
    def _log_lock_skip(self, outcome: DispatchCycleResult) -> str | None: ...
    def _log_error(self, line: str | None) -> None: ...

# cycles/__init__.py
CYCLES: list[Cycle] = [
    LaunchBotCycle(dispatch=run_dispatch_cycle, client_factory=create_jenkins_client)
]
```

## HOW

Imports (never from `mcp_coder.cli`, import-linter `hub_core_ui_free`):
`workflows.coordinator.cycle` (`DispatchCycleResult`, `DispatchRecord`,
`run_dispatch_cycle`), `workflows.coordinator.dispatch_lock` (`DispatchLockError`),
`jenkins_operations.client` (`JenkinsClient`, `JenkinsError`, `create_jenkins_client`),
`utils.repo_config` (`load_repo_config`, `validate_repo_config`),
`utils.user_config` (`get_dispatch_delay_seconds`),
`workflow_utils.rate_limit` (`as_rate_limit`).
No locks on the instance memory: the engine never runs one cycle twice at once.

## ALGORITHM

```
names = [r for r in ctx.repos if no bot_config_error(r)]   # warn once per (repo, msg)
if not names: return CycleResult(global_facts={BOT_SUMMARY: Fact("no repo with executor settings", None)})
records = []; rate_limit = None
try:  outcome = dispatch(list(names), client_factory(), force_refresh=False, log_level="INFO",
                         delay=get_dispatch_delay_seconds(), stop=ctx.stop, records=records, owner="hub")
      self._log_error(None)
      summary = self._log_lock_skip(outcome) or _summary(outcome)
except Exception as exc: rl = as_rate_limit(exc) -> rate_limit, "rate limited"
      elif JenkinsError | DispatchLockError | ValueError -> self._log_error(f"bot cycle failed: {exc}"); "failed: <exc>"
      else: raise
return CycleResult(global_facts={BOT_SUMMARY: Fact(summary, None)}, rate_limit=rate_limit)
```

- `_summary(outcome)`: `"<n> started"`, plus `", failed"` / `", stopped"`.
  When `outcome.failed`: one `logger.warning("bot cycle failed: dispatch stopped after an error")`.
- `_log_lock_skip(outcome)`: `line = f"lock held by {holder.owner}"` (or
  `"lock held by unknown holder"` when `holder is None`) if `lock_skipped`, else
  `None`. If `line != self._skip_line`: log `line` or `"dispatch lock free again"`
  at INFO, store it. Return `line`. Not called on the error paths.
- `_log_error(line)`: same rule as the lock-skip line, so a persistent error
  (e.g. missing Jenkins credentials every minute) is logged once, not every cycle.
  If `line != self._error_line`: log `line` at WARNING, or
  `"bot cycle running again"` at INFO when `line is None`; store it. Called with
  the error line on the handled-error path and with `None` once `dispatch`
  returned (normal run or lock skip); not called on the rate-limit path (the
  engine logs that once itself). The summary `"failed: <exc>"` is set on every
  handled-error run regardless.
- The client is built inside the `try`, after the repo filter: missing Jenkins
  credentials (`ValueError`) and "no repo left" take no dispatch lock.
- The `records` list is consumed in step 3; here it is only passed through.

## DATA

`CycleResult(global_facts={BOT_SUMMARY: Fact(<text>, None)}, rate_limit=<GitHubRateLimitError | None>)`,
`log_lines=()`.

## Guard fixture (`tests/hub/conftest.py`)

Autouse fixture `bot_wiring`: for every `LaunchBotCycle` in `cycles.CYCLES`, first
record its original `(_dispatch, _client_factory)` pair, then `monkeypatch.setattr`
both with a recorder that appends the call and raises; at teardown
`assert not calls, "real run_dispatch_cycle reached in tests/hub"`. The fixture
returns the recorded originals as a list of pairs (in `CYCLES` order), so a test
that requests `bot_wiring` can assert the real wiring.

## Tests (first) — `tests/hub/core/cycles/test_launch_bot.py`

Fixtures patch `launch_bot.load_repo_config` / `launch_bot.validate_repo_config`
(per-repo scripted errors) and `launch_bot.get_dispatch_delay_seconds` (returns 7).
A `FakeDispatch` records its arguments and returns a scripted
`DispatchCycleResult` or raises; a fake client factory returns a sentinel.

- Arguments: names in `ctx.repos` order, the factory's client, `force_refresh=False`,
  `log_level="INFO"`, `delay=7`, `stop is ctx.stop`, `owner="hub"`, a list for `records`.
- Repo filter: a repo with a config error is skipped, the others dispatch; the
  warning is logged once across two runs of one instance; none left → dispatch and
  client factory not called, summary `"no repo with executor settings"`.
- Summary on every handled path: started / failed / stopped, lock skip (owner and
  unknown holder), `JenkinsError`, `DispatchLockError`, `ValueError` from the client
  factory, rate limit (`CycleResult.rate_limit` set). `RuntimeError` re-raises.
- Lock-skip lines: same owner twice → one line; owner change → new line; skip ended
  → `"dispatch lock free again"`; changed `pid`/`started` only → no line.
- Handled-error lines: the same `JenkinsError` message in two runs → one WARNING;
  a different message → a new WARNING; a following normal run → one
  `"bot cycle running again"` INFO line; the summary is `"failed: …"` on each
  error run.
- `log_lines == ()` always.
- Engine (via `engine_factory`, `cycles=[LaunchBotCycle(fakes)]`, registry `make_registry("a")`):
  - `launch.bot` and `repos.a.bot` on → dispatch called after `start()`;
  - `HubOptions(no_launch=True)` → never called, and `hub.json` content unchanged after `stop()`;
  - fake dispatch waits on `stop`; turning `launch.bot` off sets it (dispatch sees it set);
  - `engine.stop()` while the fake dispatch runs → returns only after the dispatch
    finished (a flag set at its end is true). Use events, no duration asserts.
- `CYCLES` holds exactly one `LaunchBotCycle` with name `launch_bot`, toggle `bot`,
  cost `github`, interval 1 min, and its wiring (from the `bot_wiring` fixture, the
  originals recorded before the guard patched them) is
  `(run_dispatch_cycle, create_jenkins_client)` (identity checks).
- Any test that sets a logger level restores it.
