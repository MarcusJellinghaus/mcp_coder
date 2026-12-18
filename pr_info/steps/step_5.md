# Step 5 — Hub source `repo_alerts`

## LLM prompt
Read `pr_info/steps/summary.md` (section "Hub", first bullet) and this file. Implement
step 5 only: the `repo_alerts` fact source, registered in `SOURCES` and
`FOOTER_ONLY_SOURCES`, tests first. One commit.

## WHERE
- `src/mcp_coder/hub/core/sources/repo_alerts.py` (new; `sources/pr_health.py` is at the
  size limit)
- `src/mcp_coder/hub/core/sources/__init__.py` — append `RepoAlertsSource()` to `SOURCES`
- `src/mcp_coder/hub/core/publish.py` — `FOOTER_ONLY_SOURCES = frozenset({CPU_SOURCE,
  REPO_ALERTS_SOURCE})`
- `tests/hub/core/sources/test_repo_alerts.py` (new)
- `tests/hub/core/test_app.py::test_sources_are_registered` — append `RepoAlertsSource`
- Docs: `docs/hub/data-model.md` §5.1 store table (the shared alerts cache file) and the
  source list; `docs/hub/data-inventory/repo.md` (repo security alerts).

## WHAT
```python
SOURCE_NAME = "repo_alerts"

@dataclass(frozen=True)
class RepoAlertsEntry:
    alerts: RepoAlerts | None      # None: never read successfully
    error: str | None = None       # last read error of this repo

REPO_ALERTS: PartKey[Mapping[RepoName, RepoAlertsEntry]] = PartKey(SOURCE_NAME)

def _read(repo_url: str, force: bool) -> RepoAlerts:
    return get_repo_alerts(BaseGitHubManager(repo_url=repo_url), force=force)

class RepoAlertsSource:
    name = SOURCE_NAME
    cost: Literal["github"] = "github"
    interval = timedelta(days=3650)   # runs once at start; timedelta.max * factor overflows
    after: tuple[str, ...] = ()
    def __init__(self, *, read=_read, clock=utc_now) -> None   # self._entries = None
    def enabled(self, settings: Settings) -> bool               # True
    def poll(self, ctx: PollContext) -> SourceResult
```

## HOW
- Shown repos: `ref for ref in ctx.repos.refs if ctx.settings.get(f"repos.{ref.name}.show")`
  (as `IssueCacheSource`).
- Rate limits: `raise_if_rate_limited(exc)` from `mcp_coder.workflow_utils.rate_limit`;
  the engine then pauses, keeps the old global fact and sets `Fact.error`
  (`EngineState.mark_error`). Repos read earlier in that poll keep their old data
  (accepted).
- A source never runs concurrently with itself → `self._entries` needs no lock (as
  `CpuSource._primed`).
- F5 calls the source; the skip returns `SourceResult()` (DONE, fact kept). Manual
  refreshes bypass budget stretching; a rate-limit pause skips them (PAUSED) — engine
  behaviour, nothing to add.

## ALGORITHM
```
if self._entries is not None and not ctx.full: return SourceResult()
entries = {}
for ref in shown refs:
    try: entries[ref.name] = RepoAlertsEntry(self._read(ref.repo_url, ctx.full))
    except Exception as exc:
        raise_if_rate_limited(exc)
        old = (self._entries or {}).get(ref.name)
        entries[ref.name] = RepoAlertsEntry(old.alerts if old else None, str(exc))
self._entries = entries
return SourceResult(global_facts={REPO_ALERTS: Fact(entries, self._clock())})
```
`force` = `ctx.full`: the first read (start, no force) goes through the shared cache;
Shift+F5 and the dialog's Refresh (`engine.refresh(SOURCE_NAME, full=True)`) force.

## DATA
Global fact value: `dict[RepoName, RepoAlertsEntry]` of the repos shown at read time.
`SourceResult(global_facts=...)` only → footer-only publish.

## Tests (write first)
- First poll (`full=False`) reads every shown repo with `force=False`; hidden repos skipped.
- Second poll `full=False` → `SourceResult()`, no read (F5 makes no request).
- Poll `full=True` → every shown repo read with `force=True`.
- First poll raises a rate limit → `_entries` stays None → next `full=False` poll reads.
- Non-rate-limit error for one repo on a full poll → previous alerts kept, `error` set;
  other repos updated.
- Rate limit in the second repo → raises.
- `RepoAlertsSource` in `SOURCES` (last); `SOURCE_NAME in FOOTER_ONLY_SOURCES`.
