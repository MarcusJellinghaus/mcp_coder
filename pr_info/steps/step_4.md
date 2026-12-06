# Step 4 — Engine (b): rate-limit pause, interval policy, staleness, busy rows / repo slots, log handlers, `stop()`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`), plus issue #1569's Engine bullets on busy rows, busy repos, rate limits, interval policy, `stop()`, and the Constraints "Staleness" and "Worker threads". Steps 1–3 are merged. Implement step 4 only, test first, with fake sources / cycles / actions, a fake clock and a fake `IntervalPolicy`. Tests that use hanging fakes release them at teardown. In this same step, add `vulture_whitelist.py` entries for every field and protocol slot added here but not yet used. Run pylint, pytest (fast unit run), mypy, lint-imports and vulture; format; one commit.

## WHERE

- New: `src/mcp_coder/hub/core/staleness.py`
- Extend: `engine.py`, `engine_cycles.py`, `scheduler.py`, `state.py`, `publish.py`, `app.py`
- Tests (under `tests/hub/core/`, mirroring the source tree): `test_staleness.py`, `test_engine_rate_limit.py`, `test_engine_policy.py`, `test_engine_busy.py`, `test_engine_stop.py`, `test_engine_log_handlers.py`; the `build_engine` part of the log-handler test goes into `test_app.py`

## WHAT

### `engine.py`

```python
class IntervalPolicy(Protocol):
    def interval_for(self, item: FactSource | Cycle, snapshot: HubSnapshot) -> timedelta | None: ...   # None = paused

class DefaultIntervalPolicy:
    def interval_for(self, item: FactSource | Cycle, snapshot: HubSnapshot) -> timedelta | None:   # returns item.interval

class HubEngine:   # new keywords
    def __init__(..., interval_policy: IntervalPolicy | None = None, log_handlers: Mapping[str, logging.Handler] | None = None, ...)
    log_handlers: Mapping[str, logging.Handler] (property)
```

### `scheduler.py`

```python
def due(states, intervals, now, *, paused: bool, github: frozenset[str]) -> list[str]   # paused → github items never due
def current_intervals(items: Sequence[FactSource | Cycle], policy: IntervalPolicy, snapshot: HubSnapshot) -> dict[str, timedelta | None]
    # github cost → policy.interval_for(item, snapshot); local → item.interval
```

### `staleness.py`

```python
STALE_FACTOR = 3
def is_stale(fact: Fact[Any], interval: timedelta | None, now: datetime) -> bool
def global_stale(global_facts: Mapping[str, Mapping[PartKey[Any], Fact[Any]]], intervals: Mapping[str, timedelta | None], now: datetime) -> frozenset[str]
def row_stale(issue: Fact[IssueData], parts: Mapping[str, Fact[Any]], global_names: frozenset[str],
              intervals: Mapping[str, timedelta | None], now: datetime) -> frozenset[str]
```

### `state.py`

```python
def try_start_row(self, key: IssueKey, busy_label: str | None) -> bool    # False when the row already runs an action
def finish_row(self, key: IssueKey) -> None                               # busy cleared
def try_start_repo(self, repo: RepoName) -> bool
def finish_repo(self, repo: RepoName) -> None
```
State keeps `busy_rows: set[IssueKey]` and `busy_repos: set[RepoName]`; `RowMemory.busy` holds the label (`None` label = no marker, row still locked).

### `publish.py`

`PublishInputs` gains `intervals: Mapping[str, timedelta | None]` and `paused_until: datetime | None`; `build_snapshot` fills `RowView.stale`, `RepoState.stale` / `paused`, `HubSnapshot.paused_until`, and `CycleState.paused_until` comes from the engine.

### `app.py`

`build_engine` builds `log_handlers.build_log_handlers(log_handlers.LOG_HANDLERS, store.snapshot())` (read at call time) and passes them plus `DefaultIntervalPolicy()`. Tests calling `build_engine` pass `registry_provider` and a temporary `settings_path`, so they never read the user's `config.toml` or `hub.json`.

## HOW

- `as_rate_limit` and `log_rate_limit_stop` from `mcp_coder.workflow_utils.rate_limit`; `GitHubRateLimitError` from `mcp_coder.mcp_workspace_github`.
- The scheduler re-evaluates `current_intervals(...)` on **every** `tick()` (not only when a run ends) using the latest snapshot, so a changed interval or a resume applies at the next tick. `SourceState.next_due` = `None` while the interval is `None`.
- `refresh(...)` bypasses the policy, but not the rate-limit pause — which applies to `github` sources only; a refresh of a local source still runs during the pause.
- Log handlers: `start()` adds every handler to the root logger in mapping order (spec `order`); `stop()` removes each inside `try/except Exception` (already closed or removed is fine; `removeHandler` of an absent handler is a no-op).

## ALGORITHM

Rate-limit pause:
```
_pause(exc): until = exc.reset_at or now + 5 min
  with _sched_lock: if not currently paused: log_rate_limit_stop(exc) (once per pause); _paused_until = max(_paused_until or until, until)
_finish_source: if as_rate_limit(err) → _pause(...) (any source, so the local sessions source pauses too), then the failing-run rule as before
_finish_cycle: result.rate_limit → merge the partial facts first, then _pause; a cycle raising a rate limit → _pause
paused = _paused_until is not None and clock() < _paused_until    # github sources and all cycles not due
refresh(name) while paused: github source → its sub-future resolves at once to PAUSED, no fetch; local source (e.g. "sessions") → runs as usual
refresh(None) while paused: github sources PAUSED, local sources run; combined outcome ERROR if any ERROR, else PAUSED if any PAUSED, else DONE
action: except Exception as exc: rl = as_rate_limit(exc); message = f"GitHub rate limit, resets at {reset:%H:%M} UTC" (or "reset time unknown"); never pauses
```

`after=` suppression:
```
for follower in followers: interval = current interval; if interval is None: skip    # paused by policy
                           if paused and follower is github cost: skip            # rate-limit pause
```

Staleness:
```
is_stale(fact, interval, now): fact.error is not None or (interval and fact.fetched_at and now - fact.fetched_at > 3 * interval)
global_stale: names of global parts stale by their producer's interval; add "status_rows" when "sessions_summary" or "launch_preview" is stale
row_stale: {"issue"} if issue fact stale by intervals["issue_cache"]; each row part (name = producer) stale by intervals[name]; | global_names
paused (rate limit) → every stale set is empty and RepoState.stale is False
RepoState.stale = repo_fetched[repo] older than 3 * intervals["issue_cache"]
```

Busy rows / repo slots in `run_action`:
```
row action: key required; if not state.try_start_row(key, action.busy_label): return resolved Future(ActionResult(ok=False, message="row is busy"))
repo action: repo required; if not state.try_start_repo(repo): return resolved Future(ActionResult(ok=False, message="repo is busy"))
(both under the merge lock on the caller's thread); then submit a publish (busy marker shows at once), then submit the action
finish (publish worker): try: merge result; finish_row / finish_repo; publish   (busy cleared before the publish, so that snapshot shows it gone)
                         except Exception: log
                         finally: finish_row / finish_repo again (idempotent, frees the slot if the merge raised); resolve future   (step 3's finish-path guard)
applies(row, repo, snapshot) receives repo only for repo actions (None otherwise) — callers (H1b) check it; run_action does not re-check
```

`stop()`:
```
_stopping.set(); join loop thread
CycleRunner.stop_all()                       # sets every stop event, joins each cycle worker without timeout
source / action / publish workers: shutdown(timeout=stop_timeout)   # daemon threads: a hung one never blocks exit
detach log handlers (tolerant); settings.set_on_change(None)
```

## DATA

- `HubSnapshot.paused_until` set during a pause; `RepoState.paused` True for every repo during a pause.
- `RowView.stale` holds part names: `"issue"`, row part names (`"sessions"`), global part names (`"launch_preview"`, `"me"`, `"status_rows"`).

## Tests (write first; paths relative to `tests/hub/core/`)

- `test_staleness.py`: table for `is_stale` (error, age just below / above 3 × interval, `None` interval); a stretched interval does not grey; `launch_preview` / `me` stale by `issue_cache`'s interval; `status_rows` stale exactly when `sessions_summary` or `launch_preview` is; row stale set contains only listed parts.
- `test_engine_rate_limit.py`: a github source raising `GitHubRateLimitError(reset_at=…)` pauses github sources and cycles until `reset_at`, logs the stop line once; unknown reset → 5 min; the local `sessions`-named fake raising a rate limit pauses too, its previous facts stay; `refresh(<github source>)` during the pause → PAUSED without a poll; `refresh("sessions")` (local fake) during the pause polls and resolves DONE; a cycle returning partial facts plus `rate_limit` → facts merged, engine paused; an action raising a rate limit → `ok=False`, message names the reset time, sources and cycles keep running; nothing stale during the pause.
- `test_engine_policy.py` (fake policy, fake clock): changed interval applies at the next `tick()` without a run ending; `None` → no `next_due`, never runs; resume (`None` → interval) applies at the next tick; a follower paused by the policy is not started by `after=`; `refresh(src)` runs a policy-paused source → DONE (ERROR when it fails).
- `test_engine_busy.py`: `run_action` on a row sets `busy` to `busy_label` before the action runs (blocking fake action) and publishes it without a poll; a second action for that row → rejected `ok=False`, never submitted; busy clears after the merge; `busy_label=None` → no marker but still one action per row; repo action reaches `ActionContext.repo`; a second repo action for the same repo is rejected; a repo action for another repo and a row action on the busy repo's issue still run; the slot frees after the merge.
- `test_engine_stop.py`: while a fake source hangs in `poll`, a fake action's `run_action` future resolves and a publish (e.g. `set_view_mode` future plus a new `on_snapshot` call) happens, both within a short timeout (e.g. 2 s); `stop()` during a fake cycle's run sets its `stop` event and returns only after the cycle returned; a hanging fake source and a hanging fake action delay `stop()` by at most `stop_timeout` (+ margin); every `hub-*` worker thread is a daemon; release the hanging fakes at teardown.
- `test_engine_log_handlers.py`: two fake `LogHandlerSpec`s registered out of order → attached in `order` on `start()`; `engine.log_handlers[id]` works; after `stop()` neither is on the root logger; `stop()` succeeds when a handler was closed or removed beforehand.
- `test_app.py` (extend): `build_engine` reads `LOG_HANDLERS` at call time (monkeypatch; `registry_provider` and a temporary `settings_path` passed).
