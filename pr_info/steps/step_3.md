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

@contextmanager
def session_change_locks() -> Iterator[None]:
    """Hold ``SESSIONS_LOCK`` then ``DETECTION_LOCK`` (always this order)."""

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
    ) -> None:
        self._launch, self._load_config, self._load_store = launch, load_config, load_store
        self._log = LaunchLog()
        self._last_facts: dict[IssueKey, Fact[tuple[LaunchOutcome, ...]]] = {}
        """Row facts of the last result this instance returned (for a stopped run)."""

    def run(self, ctx: CycleContext) -> CycleResult: ...

    def _carry_over(self, ctx: CycleContext) -> CycleResult:
        """Result of a stopped run: the previous row facts and capacity fact, unchanged."""
```

Helpers (private, module level):

```python
def _delivered(ctx: CycleContext) -> bool          # every ctx.repos has snapshot.repos[name].last_fetched
def _row_facts(outcomes, registry, now) -> dict[IssueKey, Fact[tuple[LaunchOutcome, ...]]]
def _prev_capacity(ctx: CycleContext) -> dict[PartKey[Any], Fact[Any]]
    # {LAUNCH_CAPACITY: ctx.snapshot.global_facts[LAUNCH_CAPACITY]} if present, else {}
```

## HOW

- Import `DETECTION_LOCK` from `..detection_lock`; `run_launch_cycle` from
  `mcp_coder.workflows.vscodeclaude.cycle`; `load_vscodeclaude_config` from
  `...config`; `load_sessions` from `...sessions`; types from `...types`;
  `GitHubRateLimitError` from `mcp_coder.mcp_workspace_github`.
- `with SESSIONS_LOCK, DETECTION_LOCK: yield` gives the order in one statement.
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
if not _delivered(ctx): return CycleResult()
outcomes: list[LaunchOutcome] = []
with session_change_locks():
    if ctx.stop.is_set(): return self._carry_over(ctx)   # keep the previous facts
    config = self._load_config(); cache = snapshot_cache(ctx.snapshot, ctx.registry, self._load_store()["sessions"])
    try:
        res = self._launch([r.name for r in ctx.registry.refs], config, max_sessions=config["max_sessions"],
                           cleanup=True, repo_filter=None, skip_github_install=False, cached_issues_by_repo=cache,
                           enabled_repos=list(ctx.repos), log_level=logging.DEBUG, outcomes=outcomes)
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
- The not-delivered return stays `CycleResult()`: it only happens before the
  first delivery, when there are no previous facts.

- `_row_facts`: group outcomes with `issue is not None` by
  `registry.canonical_key(o.repo, o.issue)`, skipping unknown repos (their lines
  are still logged). Value is `tuple(outcomes)`, `fetched_at=now`
  (`datetime.now(UTC)`).
- `ctx.stop` is checked after the locks are taken (the wait can be long) and
  before the G2 call. Once G2 has started, the run finishes.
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
  - `enabled_repos == list(ctx.repos)`;
  - `cleanup=True`, `repo_filter=None`, `skip_github_install=False`,
    `log_level=logging.DEBUG`;
  - `max_sessions` from the injected config;
  - `cached_issues_by_repo` from the snapshot.
- Not delivered (`snapshot.repos[name].last_fetched is None`, or the repo missing
  from `snapshot.repos`) → `launch` not called, `CycleResult()` returned.
- `ctx.stop` set → `launch` not called; the result carries the previous
  `LAUNCH_CAPACITY` fact from `ctx.snapshot.global_facts` and the row facts of
  the same instance's previous run (first run: none), and nothing is logged.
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
