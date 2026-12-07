# Step 3 — Shared locks / snapshot cache + the `interactive_launch` cycle

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only.
> Write the tests first, then the code. Run the checks listed in the summary
> (format, pylint, mypy, fast pytest, lint-imports); all must pass. Produce one
> commit for this step.

## WHERE

- New: `src/mcp_coder/hub/core/interactive.py`
- New: `src/mcp_coder/hub/core/cycles/interactive_launch.py`
- Modified: `src/mcp_coder/hub/core/cycles/__init__.py`
  (`CYCLES: list[Cycle] = [InteractiveLaunchCycle()]`)
- New tests: `tests/hub/core/test_interactive.py`,
  `tests/hub/core/cycles/test_interactive_launch.py`

## WHAT

`interactive.py` (module docstring: shared by the Launch interactive cycle and
the session row actions):

```python
SESSIONS_LOCK = threading.Lock()
"""Process-local: no concurrent writes to the sessions file, no duplicate launch."""

LOCK_POLL = 0.5
"""Seconds per ``SESSIONS_LOCK`` wait before ``stop`` is checked again."""

@contextmanager
def session_change_locks(
    stop: threading.Event | None = None, poll: float = LOCK_POLL
) -> Iterator[bool]:
    """Hold ``SESSIONS_LOCK`` then ``DETECTION_LOCK`` (always this order).

    Yields ``True`` with both locks held. With ``stop``, ``SESSIONS_LOCK`` is
    awaited in ``poll``-second waits; once ``stop`` is set while waiting, it
    yields ``False`` without taking either lock."""

def snapshot_cache(
    snapshot: HubSnapshot,
    registry: RepoRegistry,
    sessions: Sequence[VSCodeClaudeSession],
) -> dict[str, dict[int, IssueData]]:
    """G2's ``cached_issues_by_repo`` from the snapshot: keyed by ``RepoRef.full_name``,
    plus a ``session["repo"]`` alias where the sessions file spells a repo differently."""
```

`cycles/interactive_launch.py`:

```python
CYCLE_NAME = "interactive_launch"

@dataclass(frozen=True)
class LaunchCapacity:
    current: int
    max_sessions: int

LAUNCH_OUTCOMES: PartKey[tuple[LaunchOutcome, ...]] = PartKey(CYCLE_NAME)
"""Row facts of the last run; the part name must equal the cycle name."""
LAUNCH_CAPACITY: PartKey[LaunchCapacity] = PartKey("launch_capacity")

LaunchFn = Callable[..., LaunchCycleResult]

class InteractiveLaunchCycle:
    name = CYCLE_NAME
    cost: Literal["github"] = "github"
    interval = timedelta(minutes=3)
    toggle: Toggle = "interactive"

    def __init__(
        self,
        launch: LaunchFn = run_launch_cycle,
        load_config: Callable[[], VSCodeClaudeConfig] = load_vscodeclaude_config,
        load_store: Callable[[], VSCodeClaudeSessionStore] = load_sessions,
        lock_poll: float = LOCK_POLL,
    ) -> None:
        self._launch, self._load_config, self._load_store = launch, load_config, load_store
        self._lock_poll = lock_poll
        self._log = LaunchLog()
        self._last_facts: dict[IssueKey, Fact[tuple[LaunchOutcome, ...]]] = {}
        """Row facts of the last result this instance returned (for a stopped run)."""

    def run(self, ctx: CycleContext) -> CycleResult: ...

    def _carry_over(self, ctx: CycleContext) -> CycleResult:
        """Result of a stopped run: the previous row facts and capacity fact, unchanged."""
```

Helpers (private, module level):

```python
def _delivered(ctx: CycleContext) -> list[RepoName]  # ctx.repos whose snapshot.repos[name].last_fetched is set, in order
def _row_facts(outcomes, registry, now) -> dict[IssueKey, Fact[tuple[LaunchOutcome, ...]]]
def _prev_capacity(ctx: CycleContext) -> dict[PartKey[Any], Fact[Any]]
    # {LAUNCH_CAPACITY: ctx.snapshot.global_facts[LAUNCH_CAPACITY]} if present, else {}
```

## HOW

- Import `DETECTION_LOCK` from `..detection_lock`; `run_launch_cycle` from
  `mcp_coder.workflows.vscodeclaude.cycle`; `load_vscodeclaude_config` from
  `...config`; `load_sessions` from `...sessions`; types from `...types`;
  `GitHubRateLimitError` from `mcp_coder.mcp_workspace_github`.
- `session_change_locks` keeps the order in one place:

  ```
  if stop is None: SESSIONS_LOCK.acquire()
  else:
      while not SESSIONS_LOCK.acquire(timeout=poll):
          if stop.is_set(): yield False; return
  try:
      with DETECTION_LOCK: yield True
  finally: SESSIONS_LOCK.release()
  ```

  The delete action calls it without `stop` (plain blocking wait, yields `True`).
- The engine already replaces a cycle's row facts and global facts on every
  merge, and pauses on `CycleResult.rate_limit`. No engine change.
- Registering the cycle is safe for existing tests: `launch.interactive`
  defaults to off, so `cycle_repos` is empty and the engine never runs it.

## ALGORITHM

`snapshot_cache`:

```
cache = {ref.full_name: {} for ref in registry.refs if ref.name in snapshot.repos}
for (repo, number), issue in snapshot.issues.items(): cache.setdefault(repo, {})[number] = issue
for s in sessions:
    ref = registry.by_full_name(s["repo"])
    if ref and s["repo"] != ref.full_name and ref.full_name in cache: cache[s["repo"]] = cache[ref.full_name]
return cache
```

`run`:

```
delivered = _delivered(ctx)
if not delivered: return self._carry_over(ctx)          # keep the previous facts
outcomes: list[LaunchOutcome] = []
with session_change_locks(ctx.stop, self._lock_poll) as held:
    if not held or ctx.stop.is_set(): return self._carry_over(ctx)   # keep the previous facts
    config = self._load_config(); cache = snapshot_cache(ctx.snapshot, ctx.registry, self._load_store()["sessions"])
    try:
        res = self._launch([r.name for r in ctx.registry.refs], config, max_sessions=config["max_sessions"],
                           cleanup=True, repo_filter=None, skip_github_install=False, cached_issues_by_repo=cache,
                           enabled_repos=delivered, log_level=logging.DEBUG, outcomes=outcomes)
    except GitHubRateLimitError as exc:
        self._last_facts = _row_facts(...)
        return CycleResult(facts=self._last_facts, global_facts=_prev_capacity(ctx), rate_limit=exc)
    finally:
        self._log.emit(outcomes)
self._last_facts = _row_facts(...)
return CycleResult(facts=self._last_facts, global_facts={LAUNCH_CAPACITY: Fact(LaunchCapacity(res.current_count, res.max_sessions), now)})

_carry_over(ctx): return CycleResult(facts=self._last_facts, global_facts=_prev_capacity(ctx))
```

- A stopped run (`ctx.stop` set while waiting for the locks) must not return an
  empty `CycleResult()`: the engine replaces the cycle's row and global facts on
  every merge, so that would wipe `LAUNCH_OUTCOMES` and `LAUNCH_CAPACITY` and
  the footer would fall back to "sessions –". `HubSnapshot` carries no row
  facts, so the previous row facts come from `self._last_facts`; the capacity
  fact comes from `ctx.snapshot`, as on the rate-limit path. No log line is
  emitted and the `LaunchLog` memory is unchanged.
- `enabled_repos` is the delivered subset of `ctx.repos`, not `list(ctx.repos)`.
  A repo whose `issue_cache` keeps failing (or a newly shown repo not fetched
  yet) would otherwise block cleanup, restart and launch for every other repo.
  The undelivered repo stays in `repo_names`, so G2's `_split_enabled` excludes
  it: its sessions are neither cleaned, restarted nor launched (still counted
  against `max_sessions`).
- No delivered repo at all → `_carry_over(ctx)`, not `CycleResult()`. This
  happens before the first delivery (nothing to keep) and also when the only
  enabled repo is newly shown and not fetched yet; an empty result would then
  wipe `LAUNCH_OUTCOMES` and `LAUNCH_CAPACITY`.

- `_row_facts`: group outcomes with `issue is not None` by
  `registry.canonical_key(o.repo, o.issue)`, skipping unknown repos (their lines
  are still logged). Value is `tuple(outcomes)`, `fetched_at=now`
  (`datetime.now(UTC)`).
- `ctx.stop` is checked while waiting for `SESSIONS_LOCK` (every `LOCK_POLL`
  seconds) and again after both locks are taken, before the G2 call. An
  `open_session` holds `SESSIONS_LOCK` across git clone and setup, and
  `CycleRunner.stop_all()` joins cycles without a timeout, so a plain blocking
  wait would hold up quitting the hub until that launch ends. Once G2 has
  started, the run finishes.
- Any exception other than a rate limit propagates (the engine logs it and keeps
  the previous facts), after `emit` in the `finally`.

## DATA

- `CycleResult.facts`: `{IssueKey: Fact[tuple[LaunchOutcome, ...]]}`.
- `CycleResult.global_facts`: `{LAUNCH_CAPACITY: Fact[LaunchCapacity]}`. On a
  rate limit or a stopped run this is the previous fact, if any; a stopped run
  also returns the previous row facts.
- `CycleResult.log_lines`: always `()`.

## Tests (write first; use `make_snapshot`, `make_registry`, `make_session` from `tests/hub/conftest.py`)

`test_interactive.py`:

- `session_change_locks()` holds both locks inside and releases both after.
- Lock order: a thread holding `SESSIONS_LOCK` blocks `session_change_locks()`
  before it touches `DETECTION_LOCK` (checked with events: `DETECTION_LOCK` is
  still free while the waiter blocks).
- Stop while waiting: a test thread holds `SESSIONS_LOCK`;
  `session_change_locks(stop, poll=0.01)` with `stop` set yields `False`, and
  `DETECTION_LOCK` was never taken. Without `stop` set it yields `True` once
  the holder releases (events).
- `snapshot_cache`:
  - keys are the registry full names, filled from `snapshot.issues`;
  - a shown repo without issues gets `{}`;
  - a session spelled `Owner/Repo` gets an alias key pointing to the same dict;
  - a session of an unconfigured repo adds nothing.

`test_interactive_launch.py` (inject a fake `launch` that records its kwargs and
fills the `outcomes` list):

- The cycle's properties: name, `cost == "github"`, 3-min interval,
  `toggle == "interactive"`, and `CYCLES` contains it.
- Parameters passed to `launch`:
  - `repo_names` = every configured section (including repos not in `ctx.repos`);
  - `enabled_repos == list(ctx.repos)` when every enabled repo is delivered;
  - with one enabled repo not delivered, `enabled_repos` holds only the
    delivered ones (and `repo_names` still holds every section);
  - `cleanup=True`, `repo_filter=None`, `skip_github_install=False`,
    `log_level=logging.DEBUG`;
  - `max_sessions` from the injected config;
  - `cached_issues_by_repo` from the snapshot.
- No enabled repo delivered (`snapshot.repos[name].last_fetched is None`, or
  the repo missing from `snapshot.repos`) → `launch` not called; the result
  carries the previous `LAUNCH_CAPACITY` fact and the instance's previous row
  facts (first run: an empty result).
- `ctx.stop` set → `launch` not called; the result carries the previous
  `LAUNCH_CAPACITY` fact from `ctx.snapshot.global_facts` and the row facts of
  the same instance's previous run (first run: none), and nothing is logged.
- `ctx.stop` set while a test thread holds `SESSIONS_LOCK` (cycle built with
  `lock_poll=0.01`) → `run` returns the carried-over result without waiting for
  the release; `launch` not called.
- Outcomes become row facts keyed canonically; `issue=None` and unknown repos
  give no row fact; `log_lines == ()`.
- Outcomes are logged on `mcp_coder.hub.launch` (`caplog`).
- `LAUNCH_CAPACITY` comes from `LaunchCycleResult.current_count` / `max_sessions`.
- Two runs: the second run's result holds only its own facts.
- Rate limit: the fake appends one outcome, then raises `GitHubRateLimitError`.
  The result has that outcome's row fact, `rate_limit is exc`, and the previous
  capacity fact taken from `ctx.snapshot.global_facts`. The outcome's line is
  logged.
- While `launch` runs, `SESSIONS_LOCK.locked()` and `DETECTION_LOCK.locked()` are
  both true. This is the test that the `sessions` source (which takes
  `DETECTION_LOCK`) and the cycle never run detection at once.
