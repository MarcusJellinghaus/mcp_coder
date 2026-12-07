# Summary — Hub: Jenkins column, mismatch warning, executor footer (#1573)

Part of epic #1561 (step F2). Read first: `docs/hub/architecture.md` §3–§4, `docs/hub/data-model.md` §3 (`RowMemory`) and §4.7 (`JenkinsPart`), issue #1573 (rules table M1–M3 / W).

## Goal

Per row the hub shows the issue's Jenkins build (`#412 · 23 min`, `#412 · waiting`, `#411 ✗ failure`, `#411 ✓`), warns dark red when label and build disagree (M1–M3), explains why a `bot_pickup` row waits, shows executors / queue / CPU in the footer, overlays the label a just-finished build logged, and re-reads that issue once (`build_refresh`). Jenkins is opened only through the console link.

## Architectural / design changes

All new code plugs into H1a's extension points with one registration line each. No H1a engine change.

| Layer | New piece | Notes |
|---|---|---|
| `jenkins_operations` (infrastructure) | `label_mismatch.py`: `check_label_mismatch(MismatchFacts) -> MismatchResult \| None` | Pure, plain inputs; depends on `models` only. Shared with F15 (Jenkins watch). One `GRACE_MINUTES = 3`. Result carries the reason text, so hub and F15 word it the same. |
| `hub.core.sources` | `jenkins.py` (`JenkinsSource`, name `jenkins`, `local`, 10 s) | Per poll: `get_executor_summary()` then `get_builds_overview(paths, recent_limit=50)` over the distinct `executor_job_path`s of shown repos. Publishes row part `JENKINS`, global `EXECUTORS`, global `FINISHED_BUILDS`; memory functions write `last_build` and set / clear `pending_label`. First successful poll = baseline. No credentials → `EXECUTORS = Fact(None)` (not configured, no error). Credentials / client cached by `config.toml` mtime. |
| `hub.core.sources` | `build_refresh.py` (`BuildRefreshSource`, `github`, 60 s, `after=("jenkins",)`) | Reads `FINISHED_BUILDS`, active keys only, `refresh_issue_in_cache` per issue; dedup by its own set of `BuildKey`s, trimmed to what `FINISHED_BUILDS` still lists. |
| `hub.core.sources` | `cpu.py` (`CpuSource`, `local`, 3 s) | Sole caller of `psutil.cpu_percent(interval=None)`; first reading discarded; global `CPU`. |
| `hub.core.assess` | `jenkins_cell.py` (order 150), `jenkins_mismatch.py` (order 200) | Pure. Cell → `JENKINS_CELL`. Mismatch → `Attention.DARK_RED` + reason, or a wait why-line. |
| `hub.core.columns` | `jenkins.py` (`JENKINS_COLUMN`, order 45) | Text / background / tooltip / sort key from `JENKINS_CELL`; `parts={"jenkins","executors"}`; double-click → `open_console`. |
| `hub.core.actions` | `open_console.py` | Row action; `webbrowser.open(<build url>console)` on the action worker (Qt-free, one registration line). |
| `hub.core.footer` | `jenkins.py` (`EXECUTORS_SEGMENT` order 40, `CPU_SEGMENT` order 50) | Executors busy / total · queue, "Jenkins: not configured", "Jenkins unreachable (last OK HH:MM)"; tooltip names the waiting build, queue and CPU. |
| `.importlinter` | contract `hub_no_jenkins_tools` | `mcp_coder.hub` ↛ `mcp_coder.jenkins_tools`. |
| `mcp_workspace_github` shim | export `refresh_issue_in_cache` | Unless F7 already added it. |

### Key data structures

```python
# jenkins_operations/label_mismatch.py
@dataclass(frozen=True)
class StepBuild:            # one build of a known step, plain values
    step: str; number: int; start: datetime; end: datetime | None
    result: str             # BuildInfo.status ("running", "success", "failure", ...)
    busy_label: str | None  # next_label of the step (caller resolves); None = unknown step
    waiting: bool = False   # running, no agent yet

@dataclass(frozen=True)
class MismatchFacts:        # every rule input
    status: str; category: str | None
    step: str | None; dispatch_label: str | None; busy_label: str | None   # of the status label
    running: StepBuild | None; queued_steps: frozenset[str]
    finished: Mapping[str, StepBuild]   # newest finished build per step
    reachable: bool; executors: ExecutorSummary | None
    status_first_seen_at: datetime; issue_read_at: datetime | None; now: datetime

@dataclass(frozen=True)
class MismatchResult:
    kind: Literal["M1", "M2", "M3", "waiting"]; reason: str

# hub/core/sources/jenkins.py
@dataclass(frozen=True)
class JenkinsPart:
    newest: BuildInfo | None                  # newest build of the issue in this poll
    finished_by_step: Mapping[str, BuildInfo] # newest finished build per step
    queued: frozenset[str]                    # steps of queue items naming the issue (truthy = queued)

@dataclass(frozen=True)
class JenkinsExecutors:                       # hub-side wrapper of G5's ExecutorSummary
    summary: ExecutorSummary
    waiting: BuildInfo | None                 # oldest running build without an agent

@dataclass(frozen=True)
class FinishedBuild:
    key: IssueKey; build: BuildInfo; log_label: str | None

JENKINS: PartKey[JenkinsPart] = PartKey("jenkins")          # == source name
EXECUTORS: PartKey[JenkinsExecutors] = PartKey("executors") # Fact(None) = not configured
FINISHED_BUILDS: PartKey[tuple[FinishedBuild, ...]] = PartKey("finished_builds")

# hub/core/sources/cpu.py
CPU: PartKey[float] = PartKey("cpu")

# hub/core/assess/jenkins_cell.py
@dataclass(frozen=True)
class JenkinsCell:
    number: int; status: str; url: str; waiting: bool
    running_minutes: int | None; step: str | None
    start: datetime; duration_ms: int | None; label: str
JENKINS_CELL: CellKey[JenkinsCell] = CellKey("jenkins")
```

### Design decisions (KISS)

- **Overlay set / clear.** `FINISHED_BUILDS` (builds that finished after the baseline, kept 2 h after `build_end`) is the finished-build record of the Jenkins source; `_overlays` remembers the keys whose `pending_label` it set. Every poll emits, per key in either, one memory function that sets `pending_label` on the poll the build finished and clears any `pending_label` with a `build_end` once `current_status(label, build_end, IssueRead([], False, None), read_at=issue_read_at)` returns no longer `[label]` — whichever build set it, also after the entry aged out. `issue_read_at = max(RowMemory.refreshed_at, snapshot.repos[name].last_fetched)`; `updated_at` is never used.
- **Baseline per job path.** Builds of a job path not polled in the previous poll (the first poll, a repo shown or given `executor_job_path` later) are baseline only: no log download, no `FINISHED_BUILDS` entry.
- **`last_build` is overwritten** with the issue's newest build of the poll (a build leaves the window only by getting older).
- **No log-download retry**: a failed download logs one warning and sets no overlay; `build_refresh` still re-reads the issue.
- **Running build = `newest` when its status is `running`**; no extra field.
- **`build_refresh` marks builds only when its poll returns** (a rate limit re-raises and nothing of that run is marked; repeats are harmless).
- **Unreachable / not configured / repo without `executor_job_path`** → no rule fires. A failed poll marks `JENKINS` and `EXECUTORS` facts with `error` (engine `mark_error`), so cells grey via `parts={"jenkins","executors"}`.

## Files

### Created

```
src/mcp_coder/jenkins_operations/label_mismatch.py
src/mcp_coder/hub/core/sources/jenkins.py
src/mcp_coder/hub/core/sources/build_refresh.py
src/mcp_coder/hub/core/sources/cpu.py
src/mcp_coder/hub/core/assess/jenkins_cell.py
src/mcp_coder/hub/core/assess/jenkins_mismatch.py
src/mcp_coder/hub/core/columns/jenkins.py
src/mcp_coder/hub/core/actions/open_console.py
src/mcp_coder/hub/core/footer/jenkins.py
tests/jenkins_operations/test_label_mismatch.py
tests/hub/core/sources/test_jenkins.py
tests/hub/core/sources/test_jenkins_finished.py
tests/hub/core/sources/test_build_refresh.py
tests/hub/core/sources/test_cpu.py
tests/hub/core/test_engine_jenkins.py
tests/hub/core/assess/test_jenkins_cell.py
tests/hub/core/assess/test_jenkins_mismatch.py
tests/hub/core/columns/test_jenkins.py
tests/hub/core/actions/test_open_console.py
tests/hub/core/footer/test_jenkins.py
tests/hub/ui/test_jenkins_column.py
```

### Modified

```
.importlinter                                     (contract hub_no_jenkins_tools)
src/mcp_coder/mcp_workspace_github.py             (export refresh_issue_in_cache, if missing)
src/mcp_coder/hub/core/sources/__init__.py        (SOURCES += Jenkins, BuildRefresh, Cpu)
src/mcp_coder/hub/core/sources/issue_cache.py     (docstring: not the only cache writer)
src/mcp_coder/hub/core/assess/__init__.py         (CONTRIBUTORS += cell, mismatch)
src/mcp_coder/hub/core/columns/__init__.py        (COLUMNS += JENKINS_COLUMN)
src/mcp_coder/hub/core/actions/__init__.py        (ACTIONS += OPEN_CONSOLE)
src/mcp_coder/hub/core/footer/__init__.py         (SEGMENTS += EXECUTORS_SEGMENT, CPU_SEGMENT)
tests/hub/core/test_app.py                        (test_sources_are_registered)
tests/hub/core/columns/test_basic.py              (test_registry_lists_columns_by_order)
tests/hub/core/assess/test_next_action.py         (test_contributor_spec)
tests/hub/core/footer/test_basic.py               (SEGMENTS assertion)
docs/hub/data-model.md                            (§3 RowMemory / footer parts, §4.7)
docs/hub/open-decisions.md                        (D-05 "of the label's step")
```

## Steps (one commit each)

1. `check_label_mismatch` + table tests + `.importlinter` contract.
2. Jenkins source: requests, build → issue mapping, `JENKINS`, `last_build`, `EXECUTORS`, baseline, credentials.
3. Finished-build path: log cache, `log_label`, `pending_label` set / clear, `FINISHED_BUILDS`.
4. Engine tests: blocked Jenkins poll, GitHub rate limit does not pause Jenkins.
5. Shim export + `build_refresh` source.
6. Jenkins cell contributor + Jenkins column.
7. `open_console` action.
8. Mismatch contributor.
9. CPU source.
10. Footer segments.
11. `hub_ui_integration` test.
12. Docs drift.

## Checks after every step

`mcp__mcp-tools-py__run_pylint_check`, `mcp__mcp-tools-py__run_pytest_check` (fast unit-test marker set from CLAUDE.md, `-n auto`), `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_lint_imports_check`, then `mcp__mcp-tools-py__run_format_code` before the commit. Tests use injected clocks and fakes; no wall-clock assertions, no network.
