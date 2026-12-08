# Step 2 — Chained loop test: park → wait → re-analyse → approve

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`)
> exactly. This step adds one test file over existing pure seams; no production code
> changes. Run `run_format_code`, pylint, mypy and pytest (`-n auto`, fast unit
> marker set from CLAUDE.md); all must pass. One commit.

## Precondition

Step 1 is committed (`AwaitingBlockerContributor` is in `CONTRIBUTORS`). If a seam
behaves differently from this file (e.g. `issues_to_park` does not park a natively
blocked `status-02`, or the bundled `01b` entry lacks
`/issue_analyse_supervisor`), the fix is outside this issue's files: write one line
to `pr_info/.blocked.txt` naming the seam and stop.

## WHERE

- New: `tests/hub/test_awaiting_blocker_loop.py` (under `tests/hub/`, not
  `tests/workflows/`: `test_module_independence` keeps the two apart).

## WHAT

Seams (all pure, offline, bundled `labels.json`):

```python
from mcp_coder.config.label_config import get_labels_config_path, get_promotions, load_labels_config
from mcp_coder.hub.core.assess import CONTRIBUTORS
from mcp_coder.hub.core.assess.base import assess_row
from mcp_coder.hub.core.labels import load_label_catalogue
from mcp_coder.hub.core.links import LINK_INDEX_BUILDERS, build_links
from mcp_coder.workflows.coordinator.core import _filter_eligible_issues
from mcp_coder.workflows.coordinator.park import issues_to_park
from mcp_coder.workflows.vscodeclaude.config import get_vscodeclaude_config
from mcp_coder.workflows.vscodeclaude.issues import _filter_eligible_vscodeclaude_issues
from mcp_coder.workflows.vscodeclaude.status import status_rows
```

Local helpers (in this file only):

```python
def _issue(number: int, labels: Sequence[str], *, open_count: int, refs: list[dict[str, Any]],
           assignees: Sequence[str] = ("me",)) -> IssueData: ...
def _relabel(issue: IssueData, old: str, new: str) -> IssueData: ...
def _approve(issue: IssueData, labels_config: dict[str, Any]) -> str: ...
    # simulated /approve: promotes_to, or promotes_to_when_blocked while blocked
def _hub_row(issue: IssueData, blocker: IssueData, rows: list[StatusRow]) -> RowView: ...
```

Tests:

```python
def test_ignore_label_alone_never_parks() -> None: ...
def test_park_wait_reanalyse_approve_loop() -> None: ...
```

## HOW

- `labels_config = load_labels_config(get_labels_config_path())` (bundled; the
  fixture catalogue's `01b` has no `commands`).
- `_hub_row`: `catalogue = load_label_catalogue()`,
  `registry = make_registry("repo")`,
  `links = build_links(LINK_INDEX_BUILDERS, {key: issue, blocker_key: blocker}, catalogue, registry)`,
  `ctx = make_context(labels=catalogue, repos=registry, links=links,
  status_rows={(r.repo_full_name, r.number): r for r in rows},
  global_facts={SESSIONS_SUMMARY: Fact(1, NOW)})`, then
  `assess_row(make_row_facts(issue), ctx, CONTRIBUTORS, selected_by=("active",), stale=frozenset())`.
- `status_rows([], {}, [(DEFAULT_REPO, i) for i in eligible], set(), set(), set(), repo_filter=None)`.
- `_approve`: find the `(current, to, blocked)` tuple of `get_promotions(labels_config)`
  whose `current` is in `issue["labels"]`; return `blocked` if `has_open_blocker(issue)`
  and `blocked` else `to`.
- Issues are repo `DEFAULT_REPO` (`owner/repo`), blocked issue #1, blocker #2,
  assignee `"me"`; vscodeclaude filter called with `github_username="me"`.

## ALGORITHM

```
blocker = open issue #2; issue = status-02 #1, open_count=1, refs=[#2 open]
park: issues_to_park([issue], cfg) -> one candidate, to_label == S01B; issue = _relabel(issue, S02, S01B)
wait: _filter_eligible_vscodeclaude_issues([issue], "me") == []; _hub_row(...).next_action == "waiting on #2"
release: blocker closed; issue open_count=0, refs=[#2 closed]
  eligible == [issue]; rows = status_rows(...) -> kind "create", action "-> Create and start"
  get_vscodeclaude_config(S01B)["commands"][0] == "/issue_analyse_supervisor"
  hub row: next "-> Create and start", why contains "blocker #2 closed — re-analysis"
approve: _approve(blocked copy) == S01B; _approve(issue) == S02; relabel -> S02
  _filter_eligible_issues([issue]) == [issue]
```

`test_ignore_label_alone_never_parks`: `status-02` issue with `wait`, `open_count=0`
→ `issues_to_park` returns `[]`; with `wait` and `open_count=1` also `[]`
(ignore label wins over the blocker).

## DATA

No production data structures change. Assertions are on `ParkCandidate.to_label`,
eligible-issue lists, `StatusRow.kind` / `.action`, `RowView.next_action` / `.why`,
and label names returned by `_approve`.

## Commit

`test(hub): chain park, wait, re-analyse and approve for status-01b`
