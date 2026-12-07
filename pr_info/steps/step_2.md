# Step 2 — `refresh_issue` row action (quick refresh of one issue)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` only. Step 1 is done. TDD: write the tests first, then the code. Do not catch exceptions in the action; the engine handles them. Run the checks listed in the summary; all must pass. Then make one commit.

## Precondition

`from mcp_workspace.github_operations.issues import refresh_issue_in_cache` must work in the project environment, and the signature must be `(repo_identifier, issue_manager, number) -> IssueData | None`. Check it with `mcp__mcp-tools-py__get_library_source`. If it is missing or the signature differs, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- Modify: `src/mcp_coder/mcp_workspace_github.py` — add `refresh_issue_in_cache` to the `mcp_workspace.github_operations.issues` import block and to `__all__` (under `# Issues`, next to `update_issue_labels_in_cache`).
- New: `src/mcp_coder/hub/core/actions/refresh_issue.py`
- Modify: `src/mcp_coder/hub/core/actions/__init__.py` — import `REFRESH_ISSUE`, append it after `OPEN_ISSUE`.
- New: `tests/hub/core/actions/test_refresh_issue.py`

## WHAT

```python
# refresh_issue.py
"""Row action ``refresh_issue``: quick refresh of one issue (R-71) via MW1."""
import dataclasses

from mcp_coder.mcp_workspace_github import IssueManager, RepoIdentifier, refresh_issue_in_cache

from ..model import Fact, HubSnapshot, RepoName, RowView
from ..rate_budget import utc_now
from ..results import ActionResult
from .base import Action, ActionContext

def _always(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool: ...
def _refresh(ctx: ActionContext, row: RowView | None) -> ActionResult: ...

REFRESH_ISSUE = Action(
    id="refresh_issue",
    label="Refresh issue",
    order=120,
    scope="row",
    applies=_always,
    run=_refresh,
    busy_label="refreshing…",
)
```

## HOW

- `IssueManager(repo_url=ref.repo_url)`: keyword argument, because the first positional parameter is `project_dir`.
- `RepoIdentifier.from_full_name(ref.full_name)`, never `from_repo_url`: it must write the same cache file the `issue_cache` source reads.
- The `_refresh` docstring says that exceptions (rate limit, `ValueError`, any other) propagate to the engine's `_run_action`. Add `# noqa: DOC502` if ruff asks for it.

## ALGORITHM

```
_refresh(ctx, row):
    if row is None: return ActionResult(ok=False, message="issue not listed")
    ref = ctx.registry.by_name(row.repo_name)
    if ref is None: return ActionResult(ok=False, message=f"repo {row.repo_name} not configured")
    read_at = utc_now()   # before the call
    data = refresh_issue_in_cache(RepoIdentifier.from_full_name(ref.full_name), IssueManager(repo_url=ref.repo_url), row.key[1])
    if data is None: return ActionResult(ok=True, removed_issues=frozenset({row.key}))
    return ActionResult(ok=True, issues={row.key: Fact(data, read_at)},
                        memory={row.key: lambda m: dataclasses.replace(m, refreshed_at=read_at)})
```

## DATA

- Success: `issues: {IssueKey: Fact[IssueData]}`, `memory: {IssueKey: MemoryUpdate}`.
- Gone (deleted or transferred): `removed_issues: frozenset[IssueKey]`.
- Guard failure: `ok=False` with a message.

## Tests (`test_refresh_issue.py`)

Patch the names in the action module: `monkeypatch.setattr(refresh_issue, "refresh_issue_in_cache", fake)` and `monkeypatch.setattr(refresh_issue, "IssueManager", FakeManager)`. `FakeManager(**kwargs)` records its kwargs; `fake` records `(repo_identifier, manager, number)` and the current thread, then returns the scripted value or raises the scripted exception. Context: `ActionContext(..., registry=make_registry("repo"), ...)`; row: `make_row()`, whose key is `("owner/repo", 1)` and repo name `"repo"`.

1. `test_refresh_returns_issue_fact_and_memory_update`:
   - one call, with `repo_identifier.full_name == "owner/repo"`, manager kwargs `== {"repo_url": "https://github.com/owner/repo"}` and number `1`;
   - `result.issues == {KEY: Fact(data, read_at)}`, with `read_at.tzinfo` set (UTC), `before <= read_at <= after`, and `read_at` no later than the moment the fake ran (record `utc_now()` inside the fake);
   - applying `result.memory[KEY]` to `RowMemory(busy="refreshing…", pending_label=PendingLabel("status-04:x"), status_first_seen_at=("status-01:created", NOW))` keeps those three and sets `refreshed_at == read_at`.
2. `test_refresh_of_gone_issue_removes_it`: the fake returns `None` → `result == ActionResult(ok=True, removed_issues=frozenset({KEY}))`.
3. `test_refresh_guard_fails_without_calling` (parametrized: `row=None`; a row with `repo_name=RepoName("other")`) → `ok is False`, and the fake is never called.
4. `test_refresh_errors_through_engine` (parametrized):
   - `GitHubRateLimitError("limit", reset_at=datetime(2026, 1, 1, 14, 5, tzinfo=UTC))` → `"GitHub rate limit, resets at 14:05 UTC"`;
   - `GitHubRateLimitError("limit", reset_at=None)` → `"GitHub rate limit, reset time unknown"`;
   - `RuntimeError("boom")` → `"boom"`.

   Start an engine with `engine_factory(sources=[FakeSource(result=SourceResult(issues=issue_facts(1)))], actions=[REFRESH_ISSUE], on_snapshot=recorder)`. Wait for the row as `_start` in `tests/hub/core/test_engine_actions.py` does (copy that small helper; do not import it). The copy waits for `len(snapshot.rows) == 1`, not `== 2`: this source has one issue (`issue_facts(1)`), so the original condition would never be met. Then, under `caplog.at_level(logging.WARNING, logger="mcp_coder.hub.core.engine")`, `engine.run_action("refresh_issue", key=KEY).result(5)`. Assert:
   - `ok is False` and the expected message;
   - exactly one call (no retry), not on `threading.main_thread()`;
   - exactly one WARNING record.
5. `test_refresh_issue_is_registered_row_action`: in `ACTIONS`; `id`, `label`, `scope == "row"`, `busy_label == "refreshing…"`; `applies(None, None, make_snapshot()) is True`.
6. `test_row_menu_lists_open_and_refresh_issue`:
   `[a.label for a in applicable_actions(ACTIONS, row=make_row(), repo=None, snapshot=make_snapshot(rows=[make_row()]), scope="row")] == ["Open issue", "Refresh issue"]`.
   The row has no PR cell, so `open_pr` does not apply. This covers the "menu shows exactly" criterion without a display.

## Commit

`feat(hub): add refresh_issue row action (quick refresh of one issue)`
