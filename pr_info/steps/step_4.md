# Step 4 — Change signatures in `_publish`; interactive signature

Phase 2. See `pr_info/steps/summary.md`, section "2. Engine run requests".

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Implement step 4 only (steps 1–3 are
> done): tests first, then code, then mypy, ruff and the pytest unit tests of the changed modules.
> One commit.

## Goal
After every **full** publish the engine compares each triggered cycle's signature with the previous
one and requests a run when it changed. The interactive cycle becomes a triggered cycle with
`min_gap = LAUNCH_GRACE_SECONDS`; its requested runs still call the full `run_launch_cycle` (step 8
changes that).

## WHERE
- `src/mcp_coder/hub/core/cycles/base.py` — `TriggeredCycle` protocol.
- `src/mcp_coder/hub/core/engine.py` — `_publish`, new `_request_changed`.
- `src/mcp_coder/hub/core/cycles/interactive_launch.py` — `min_gap`, `signature`.
- Tests: `tests/hub/core/test_engine_cycles.py`, `tests/hub/core/cycles/test_interactive_launch.py`;
  a `FakeTriggeredCycle` in `tests/hub/conftest.py` (subclass of `FakeCycle`).

## WHAT
```python
# cycles/base.py
@runtime_checkable
class TriggeredCycle(Cycle, Protocol):
    """A cycle the engine also runs when its signature of the published snapshot changes."""
    def signature(
        self, snapshot: HubSnapshot, repos: tuple[RepoName, ...], registry: RepoRegistry
    ) -> object:
        """Return a comparable projection of what the cycle acts on in ``repos``; never its own facts."""

def repo_full_names(repos: Sequence[RepoName], registry: RepoRegistry) -> frozenset[str]:
    """Return the casefolded full names of ``repos`` (config names)."""

# engine.py (HubEngine)
self._signatures: dict[str, object] = {}   # publish worker only
def _request_changed(self, snapshot: HubSnapshot, inputs: PublishInputs) -> None

# cycles/interactive_launch.py
STATUS_ROWS_KEY: PartKey[tuple[StatusRow, ...]] = PartKey(STATUS_ROWS_NAME)  # from ..staleness
class InteractiveLaunchCycle:
    min_gap = timedelta(seconds=LAUNCH_GRACE_SECONDS)
    def signature(self, snapshot: HubSnapshot, repos: tuple[RepoName, ...],
                  registry: RepoRegistry) -> object
```
Use `PartKey(STATUS_ROWS_NAME)` (imported from `..staleness`) instead of importing `publish.py`:
`PartKey` is a frozen dataclass compared by name, and cycles stay independent of the publish module.

## HOW
- `_publish`: keep a local `full = False`; set `full = True` in the full-build branch. After
  `self._snapshot = snapshot` (and before `on_snapshot`), `if full: self._request_changed(snapshot,
  inputs)`, wrapped in its own `try/except Exception: logger.exception(...)` so a failing signature
  never loses the publish. Footer-only publishes never reach it.
- `_request_changed`: for each cycle that `isinstance(cycle, TriggeredCycle)`, compute
  `repos = cycle_repos(cycle.toggle, inputs.registry, inputs.settings, self._options)` and build
  `sig = (repos, cycle.signature(snapshot, repos, inputs.registry))`. Store it; when a previous value existed and differs, call
  `self._cycle_runner.request(cycle.name, inputs.now)`. The first publish only stores.
  `cycle_repos` in the tuple makes settings/toggle changes request a run; filter/view-mode updates do
  not change it.
- Interactive `signature`: frozenset over the snapshot's `STATUS_ROWS` rows whose
  `repo_full_name.casefold()` is in `repo_full_names(repos, registry)` (the repos it acts on, as
  `plan_ops` filters) of `(row.repo_full_name, row.number, row.folder, str(row.kind))`; `frozenset()`
  without the fact.
  Only `kind` (the decided `SessionAction` or the launch-preview kind) — no reason texts, no
  `last_active*`, `inactive_since` or pid, and none of the cycle's own facts. A session going
  inactive changes its kind (KEEP_ACTIVE → SKIP), the 5-minute threshold changes it (SKIP → RESTART /
  DELETE) at the next sessions poll, so no extra wake-up is needed.
- Interactive cycle module docstring: runs on the timer and on a changed signature.

## ALGORITHM
```
# HubEngine._request_changed
for cycle in self._cycles:
    if not isinstance(cycle, TriggeredCycle): continue
    repos = cycle_repos(cycle.toggle, inputs.registry, inputs.settings, self._options)
    sig = (repos, cycle.signature(snapshot, repos, inputs.registry))
    old = self._signatures.get(cycle.name, _UNSET); self._signatures[cycle.name] = sig
    if old is not _UNSET and old != sig: self._cycle_runner.request(cycle.name, inputs.now)
```

## DATA
- Signature: `tuple[tuple[RepoName, ...], object]`; interactive projection
  `frozenset[tuple[str, int, str | None, str]]`.

## Tests (write first)
- `test_engine_cycles.py` (fake clock, `FakeTriggeredCycle` whose `signature(snapshot, repos,
  registry)` records its `repos` and returns a settable value):
  - `signature` receives the cycle's `cycle_repos(...)`; `repo_full_names` maps config names to
    casefolded full names;
  - unchanged signature over several full publishes → no request (`states()[name].requested_at is None`);
  - changed signature → request at `inputs.now`; after `DEBOUNCE` a `tick()` starts a run with
    `ctx.requested is True`;
  - first publish records only;
  - a footer-only publish (cpu-only result) does not call `signature`;
  - a settings change that changes `cycle_repos` requests a run; a filter change does not;
  - a raising `signature` is logged and the snapshot is still published.
- `test_interactive_launch.py`:
  - `signature` equal for snapshots that differ only in `LAUNCH_OUTCOMES` / `LAUNCH_CAPACITY` facts
    and in row texts (`StatusRow.status/git/vscode/action`);
  - differs when a row's `kind` changes, a row appears/disappears;
  - unchanged when only a row of a repo outside `repos` changes;
  - `isinstance(InteractiveLaunchCycle(), TriggeredCycle)`; `min_gap == timedelta(seconds=60)`.

## Checks
mypy, ruff, pytest (unit filter) on the changed test files.
