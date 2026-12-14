# Step 1 — `PrEvent` row, `pr_error`, `build_timeline(prs=())`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`) only.
Write the tests first, then the code. Run the project's checks and make exactly one commit.

## Precondition

The installed mcp-workspace must export `IssuePR`, `IssuePRs` and `query_issue_prs` from
`mcp_workspace.github_operations.issues`, and `IssuePR` must have `created_at`, `merged_at`
and `closed_at` (`get_library_source("mcp_workspace.github_operations.issues.issue_prs")`).
If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/mcp_workspace_github.py`
- `src/mcp_coder/services/issue_timeline/timeline.py`
- `src/mcp_coder/services/issue_timeline/render.py` (`row_cells` PR branch, `_pr_who` only)
- `tests/services/issue_timeline/test_timeline.py`
- `tests/services/issue_timeline/test_render.py` (`row_cells` PR test only)
- `tests/test_mcp_workspace_github_smoke.py` (`__all__` count)
- `tests/test_mcp_workspace_github_exports.py` (new export test)

`render.py` is part of this step because `row_cells` treats every row that is not a
`Period` / `StateChange` as a `BuildEntry` (`row.build`): once `PrEvent` joins
`TimelineRow`, mypy fails there without the explicit branch.

## WHAT

Shim: add `IssuePR`, `IssuePRs`, `query_issue_prs` to the existing
`from mcp_workspace.github_operations.issues import (...)` block, and to `__all__` under `# Issues`.

`timeline.py`:

```python
PrEventKind = Literal["opened", "merged", "closed"]

@dataclass(frozen=True)
class PrEvent:
    """A closing PR of the issue was opened, merged or closed (top-level row, no duration).

    Attributes:
        at: Time of the event, aware UTC.
        kind: ``opened``, ``merged`` or ``closed``.
        ref: ``#N``, or ``owner/repo#N`` for a PR in another repo.
        author: PR author's login; ``""`` for a deleted user.
        url: The PR's page on GitHub.
        role: ``bot`` when ``at`` lies in a ``bot_busy`` period (set by ``build_timeline``).
    """
    at: datetime
    kind: PrEventKind
    ref: str
    author: str
    url: str
    role: Role = "human"

TimelineRow = Period | StateChange | PrEvent | BuildEntry
```

`IssueTimeline`: add `pr_error: str | None = None` as the **last** field, and document it in
the docstring ("Why the PR part is missing; ``None`` when it loaded or found nothing.").

```python
def _in_bot_busy(rows: _PeriodRows, at: datetime) -> bool
def build_timeline(changes, builds, now, *, prs: Sequence[PrEvent] = ()) -> tuple[TimelineRow, ...]
```

`_row_time` returns `row.at` for a `PrEvent`. Update the module docstring and the
`build_timeline` docstring (PR rows, their role, and the order at equal times).

`render.py`:

```python
def _pr_who(row: PrEvent) -> str
```

- `row_cells`: add an explicit `isinstance(row, PrEvent)` branch before the build fallback:
  `(_local(row.at), "", "", _pr_who(row), f"PR {row.ref} {row.kind}")`.
- `_pr_who`:
  - role `bot` → `"bot"`;
  - `opened` → `_human_who(row.author or None)`;
  - otherwise → `"human"`.

  The PR author is not the merger, and the query has no `mergedBy`.

## ALGORITHM

```
_in_bot_busy(rows, at):
    for row in rows: if Period, duration not None, label_category(label) == "bot_busy"
        and row.start <= at <= row.start + row.duration: return True
    return False
build_timeline: after rows/children/bot_build as today:
    pr_rows = [replace(pr, role="bot" if _in_bot_busy(rows, pr.at) else "human") for pr in prs]
    timeline = [*rows, *pr_rows, *top_level]; sort by (_row_time(row), _RANK)
    _RANK: BuildEntry -> 2, PrEvent -> 1, else 0
```

Leave `_attach_builds` unchanged. Implement the rank as a small helper
`_row_rank(row) -> int`, or inline it in the sort key lambda.

## DATA

`build_timeline` returns the same tuple as before plus the PR rows, with their role set. Calls
without `prs` give exactly the old result.

## Tests (shim)

- `tests/test_mcp_workspace_github_exports.py`: add `test_issue_prs_names_exported`,
  parametrized over `IssuePR`, `IssuePRs`, `query_issue_prs`, following the existing
  `*_names_exported` tests (`hasattr(shim, name)` and `name in shim.__all__`).
- `tests/test_mcp_workspace_github_smoke.py`: change `assert len(__all__) == 54` (line 17)
  to `57` for the three new exports.

## Tests (`test_timeline.py`)

Use the existing helpers `_m`, `_sc`, `_build`. Add a helper `_pr(minutes, kind="opened")`
that returns `PrEvent(_m(minutes), kind, "#12", "alice", "https://github.com/o/r/pull/12")`.

- Parametrized role test. Changes: `_sc(0, None, P04)`, `_sc(10, P04, P05)`,
  `_sc(20, P05, P06)`, `_sc(50, P06, P07)`, with now `_m(60)`. Cases:
  - PR at 30 → `bot` (inside bot_busy);
  - at 50 → `bot` (end of bot_busy, boundary shared with the human period);
  - at 55 → `human`;
  - at 5 → `human`.
- PR in a running bot_busy period (`_sc(0, None, P06)`, now `_m(60)`, PR at 30) → `bot`.
- Order at equal times: a period, a close, a PR and a top-level build, all at the same
  minute, sort as period/close, then PR, then build.
- PR rows stay top-level: they never appear in a `Period.builds`, and an incoming
  `role="bot"` is overwritten to `human` outside any bot-busy period.

## Tests (`test_render.py`)

Use `PrEvent(T0, kind, ref, author, url, role)` rows. Parametrized `row_cells` test:

- opened, human, author `alice` → Who `human · alice`, Details `PR #12 opened`;
- opened, empty author → `human`;
- merged, human, author `alice` → `human` (no author), Details `PR #12 merged`;
- closed, human → `human`, Details `PR #12 closed`;
- opened, role bot → `bot`;
- cross-repo ref `o/other#3` → `PR o/other#3 opened`.

Duration and Phase are `""` in every case.
