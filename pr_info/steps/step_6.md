# Step 6 — Watch core: package, start gate, errors, idle, `run_watch`, test harness

## LLM prompt

> Read `pr_info/steps/summary.md` (section "One watch package in `hub/core`") and this file, `pr_info/steps/step_6.md`. Implement only this step, test first: build the test harness, write the scenario tests listed below from `docs/hub/watch-contract.md` (sections "Modes and entry sets", "Line formats", "Exit codes", "Start and exit"), then the code. The contract is the specification for every line. Steps 1–5 are done; use their `WHOSE_TURN`, `MISMATCH`, `BUILD_LIST`, `describe`, `log_block`. One commit.

## WHERE

- `src/mcp_coder/hub/core/app.py` (modify: pass-throughs)
- `src/mcp_coder/hub/core/watch/__init__.py`, `options.py`, `lines.py`, `step.py`, `labels.py`, `run.py` (new)
- `tests/hub/core/watch/__init__.py` (if sibling test packages have one), `harness.py`, `test_run.py`, `test_scenarios_start.py` (new)
- `tests/hub/core/test_app_watch.py` (extend for the pass-throughs)

## WHAT

```python
# app.py — new keyword arguments, defaults keep today's behaviour
def watch_sources(scope, *, clock=utc_now, quiet_after: timedelta = QUIET_AFTER,
                  log_cache: LogCache | None = None) -> list[FactSource]
def build_watch_engine(on_snapshot, *, settings_path=None, registry_provider=None, sources=None,
                       clock=utc_now, quiet_after: timedelta = QUIET_AFTER,
                       log_cache: LogCache | None = None) -> tuple[HubEngine, WatchScope]
# JenkinsSource(clock=clock, quiet_after=quiet_after,
#               log_cache_factory=(lambda: log_cache) if log_cache else open_log_cache)

# watch/options.py
Mode = Literal["issue", "issues", "epic", "all"]
IDLE_MINUTES = timedelta(minutes=10)          # own constant; hub cannot import jenkins_tools
JENKINS_ERROR_WINDOW = timedelta(minutes=5)

@dataclass(frozen=True)
class Entry:
    name: str        # as passed; "" in mode issue (no prefix, no names in results)
    key: IssueKey    # (RepoRef.full_name, number)

@dataclass(frozen=True)
class WatchOptions:
    mode: Mode
    entries: tuple[Entry, ...] = ()           # issue: 1; issues: listed; epic: --issues extras; all: ()
    epic: IssueKey | None = None
    repos: frozenset[RepoName] = frozenset()  # mode all: repos with an executor_job_path at start
    idle: timedelta = timedelta(minutes=20)
    stall: timedelta = timedelta(minutes=60)
    report: timedelta = timedelta(minutes=120)
    log_dir: Path = Path(".scratch")
    watch_only: bool = False
    since: float | time | None = None

# watch/step.py
@dataclass(frozen=True)
class StepOutput:
    lines: tuple[str, ...] = ()            # stdout lines, in order
    errors: tuple[str, ...] = ()           # stderr lines (e.g. "owner/repo#77: not in the issue cache")
    exit_code: int | None = None           # set when the watch ends
    keys: frozenset[IssueKey] | None = None  # new watched keys for scope.set_keys (epic mode)

class Watch:
    def __init__(self, options: WatchOptions, *, log_cache: LogCache,
                 labels: LabelCatalogue, registry: RepoRegistry) -> None: ...
    # registry: the one the engine uses (same provider as build_watch_engine's
    # registry_provider; HubSnapshot carries none). Used for build_issue
    # (<n> builds known, step 7 build lines, step 9 registry_key) and to map
    # Entry.key (full name) to its snapshot.repos[<section>] name (gate,
    # repo-error lines, "<section> #<issue>" names).
    def step(self, snapshot: HubSnapshot | None, now: datetime) -> StepOutput: ...

# watch/lines.py — pure formatters
def stamped(now: datetime, text: str) -> str                 # "[HH:MM:SS] text", local time
def entry_prefix(entry: Entry | None) -> str                  # "" or "<name> "
def listed(at: datetime | None) -> str                        # "" or "; listed HH:MM:SS"
def result_text(name: str, entries: Sequence[Entry], detail: str) -> str

# watch/run.py
class LatestSnapshot:                       # latest-wins slot, thread-safe
    def put(self, snapshot: HubSnapshot) -> None: ...
    def take(self, timeout: float) -> HubSnapshot | None: ...
def run_watch(options: WatchOptions, *, out: TextIO | None = None, err: TextIO | None = None,
              clock: Callable[[], datetime] = utc_now, engine_factory=build_watch_engine,
              log_cache: LogCache | None = None, registry_provider: RegistryProvider | None = None,
              poll_seconds: float = 1.0) -> int: ...
```

## HOW

- `Watch` keeps one private mutable state dataclass (per entry: printed labels, empty-read count, label first-seen time, printed `waiting:` text; global: started, Jenkins error start, GitHub error flags, last `last_fetched` per repo, last listed time, idle anchor, seen finished builds).
- Rows of an entry: `row.key == entry.key` in `snapshot.rows` (context rows included; never `notify.compared_rows`). A closed issue is not a row: read `snapshot.issues[key]["state"]`.
- New issue read of a repo: `snapshot.repos[name].last_fetched` changed since the last step.
- Jenkins state: `snapshot.global_facts[EXECUTORS]` with `error` → failure; with a value → good. No `EXECUTORS` fact while `snapshot.sources["jenkins"].last_error` is set → failure too (a failed first poll publishes no fact: `mark_error` only marks facts already published, WC-13). The `<error>` of the `Jenkins error:` line is `snapshot.sources["jenkins"].last_error`. Listed time = `fetched_at` of the last good `BUILD_LIST`.
- Display name of an entry in stderr lines: `entry.name or f"{entry.key[0]}#{entry.key[1]}"` (mode `issue` has `name == ""`, so its not-in-cache line reads `me/mcp_coder#43: not in the issue cache`, never `: not in the issue cache`).
- GitHub check lines: edges of `snapshot.sources["issue_cache"].last_error`, `snapshot.sources["pr_health"].last_error` and `snapshot.repos[name].error` of watched repos (`<section>: <error>`); print once per change.
- `run_watch`: `out`/`err` default to `sys.stdout`/`sys.stderr` at call time (so `--output`'s `Tee` is used); `cache = log_cache or open_log_cache()`; `labels = load_label_catalogue()`; `registry_provider` (default `RegistryLoader().current`) is passed to `engine_factory(slot.put, registry_provider=registry_provider, quiet_after=options.stall, log_cache=cache, clock=clock)` and its current registry to `Watch(..., registry=...)`, so both use the same registry; `scope.set_keys([e.key for e in options.entries] + ([options.epic] if options.epic else []))` before `engine.start()` — mode epic always watches the epic's own key, so `IssueCacheSource` reads it also when closed and shows its repo; only mode all (no entries, no epic) calls `set_keys([])`; `engine.stop()` in `finally`. Lines are written with a trailing newline and flushed one by one.
- `hub/core/watch` imports nothing from `cli`, `jenkins_tools` or `argparse`.

## ALGORITHM (`Watch.step`, this step's part)

Output order within one step (checked against WC-01, WC-02, WC-13, WC-14, WC-15, WC-49, WC-65, WC-66, WC-68):

1. Jenkins-good lines: build lines (step 7) and, when the gate opens in this step, the start-check `newest <build line>` lines.
2. Source-level GitHub check lines (`GitHub check failed: <error>; …` / `GitHub check works again`): WC-14 prints `works again` before the `label:` line of the same read.
3. GitHub-read `label:` lines (and `PR created`) of every repo with a new read.
4. Repo-error lines (`GitHub check failed: <section>: <error>; …`): WC-66 prints them after `43 label:`.
5. `Jenkins error:` lines: WC-13 prints `label:` before `Jenkins error:`.
6. When the gate opens: the not-in-cache check (exit 2, after the `label:` lines, WC-64), then — unless the start check already gave a result (WC-01, WC-02, WC-68) — `watching …; <n> builds known`.
7. `waiting:` / `next:` lines and the `RESULT:` line.

`--since` look-back lines (steps 9–11) replace the start check and come after the `label:` lines (WC-62, WC-78), not in slot 1.

```
lines  = jenkins_good_lines(snapshot)        # build lines; "newest …" if the gate opens now
lines += github_source_lines(snapshot)       # failed / works again, once per change
lines += label lines of each repo with a new read (before the watching line, WX-36)
lines += repo_error_lines(snapshot)          # once per change
lines += jenkins_error_lines_or_result(...)  # "Jenkins error: e" at outage start; after 5 min: again + RESULT jenkins-error, exit 3
if not started: open the gate when Jenkins is good and (every watched repo has last_fetched or error,
    or snapshot.sources["issue_cache"].last_error is set — a failed run leaves RepoState untouched, WC-15, WC-65);
    then not-in-cache check (exit 2), start-check result or "watching …; <n> builds known"
else: label results (WHOSE_TURN) once the row's build is not running; idle timer (no build ran, no label holds)
```

`--watch-only` (`WatchOptions.watch_only`; reference: `jenkins_tools/watch.py` lines 569 and 588 for modes `issue`/`issues`, line 495 for epic):

1. No start check: no `newest <build line>` lines and no start-check result (`problem` or a label result) when the gate opens. The gate itself is unchanged: it still waits for the first good Jenkins snapshot and each watched repo's first issue-cache result.
2. No label result (`your-turn`, `done`, `next:`, `PR created`) is decided from the issue read at start. Label results come only from a new issue read after the gate opened.
3. Modes `issue`/`issues`: the read at start prints no `label:` line, and its labels are not recorded as printed. The first read after start then prints `label:` (and `PR created`) as a change and decides the result. Epic mode prints the `label:` lines of the start read (step 11, WC-80) but still decides nothing from that read.

WC-03 check: the start read is silent → gate opens → `watching 43; 1 builds known` (no `newest` line) → the next read prints `label: status-07:code-review` → `next: /implementation_review_supervisor` → `RESULT: your-turn status-07:code-review`. The `--since` look-back still replaces the start check with `--watch-only` (step 9, WC-44).

`run_watch` loop:

```
while True:
    snap = slot.take(poll_seconds) or last;  last = snap
    output = watch.step(snap, clock())
    write output.lines to out, output.errors to err
    if output.keys is not None: scope.set_keys(output.keys)
    if output.exit_code is not None: return output.exit_code
```

## DATA

- Exit codes: `RESULT: jenkins-error` → 3; any other `RESULT:` → 0; not in the issue cache → 2 (stderr line, no `RESULT:`).
- `<n> builds known`: builds of `BUILD_LIST` that map to watched keys (`build_issue`); mode all: every build of the shown paths.

## Test harness (`tests/hub/core/watch/harness.py`)

- Registry with sections `mcp_coder` (`https://github.com/me/mcp_coder`, `Windows-Agents/Executor`) and `other` (`https://github.com/owner/repo`, same job); builds named `mcp_coder - #43 - <step> - #<n>`.
- `FakeJenkins`: scripted `ExecutorSummary`, build list, console logs and console progress; a settable error raising `JenkinsError`. Real `JenkinsSource(client_factory=lambda: fake, config_mtime=lambda: 0.0, capacity_reader=…, clock=clock, quiet_after=…, log_cache_factory=lambda: cache)`.
- Real `IssueCacheSource(keys=scope.keys, launch_preview=False)` with all four functions its `poll` calls faked through the existing `g2` / `G2` fakes (`tests/hub/core/sources/test_issue_cache.py`): `build_cached_issues_by_repo`, `get_authenticated_username` (sets `ME`), `load_sessions_strict` and `get_issue_cache_last_checked`. `last_checked` returns the `FakeClock` time and advances on each scripted read, so `last_fetched` follows the fake clock and no real GitHub call or wall-clock time is used. Scripted issues per repo, a settable exception, per-repo failures.
- `FakeSource("pr_health")` with scripted `PR` facts.
- `FakeSource("sessions")` with scripted live sessions per issue key (the facts `SessionsSource` publishes), so WC-91 (step 7) can put a live session in the snapshot.
- `LogCache(tmp_path / "cache")`, `FakeClock`, `hub.json` in `tmp_path` (launch toggles per test).
- `advance(delta)`: move the clock, `engine.tick()`, wait for the publish, feed the latest snapshot to `watch.step(snapshot, clock())`, collect output, apply `keys`. `run(max_time)` repeats until an exit code.
- `lines()`: output with `[HH:MM:SS]`, `listed HH:MM:SS` and the log-file time stamp normalised to the contract's placeholders.

## Tests (write first)

- `test_run.py`: `LatestSnapshot` keeps only the newest; `run_watch` with a fake engine factory calls `set_keys` before `start`, steps on timeout without a new snapshot, writes lines in order, returns the exit code and calls `stop()` also when `step` raises; mode all calls `set_keys([])`; mode epic without `--issues` calls `set_keys([epic])`, never `set_keys([])`.
- `test_app_watch.py`: `quiet_after` and `log_cache` reach the `JenkinsSource` built by `watch_sources`.
- `test_scenarios_start.py`: WC-01, WC-02, WC-03, WC-13, WC-15 (mode `issue`), each asserting the exact normalised lines and the exit code of the contract row; plus one single-entry not-in-cache test (stderr line `me/mcp_coder#43: not in the issue cache`, exit 2, no `watching` line). WC-11 and WC-14 need the build lines and move to step 7; WC-04 and WC-05 (mode `all`) move to step 9.
