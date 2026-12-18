# Step 4 — Fetching the done titles in the chart action

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 4** from `pr_info/steps/step_4.md`: the `dependency_chart` action loads the sub-issue titles of the group's open epics into `DONE_TITLES` on the action worker, skipped while the rate limit pauses polls; the chart dialog's `on_snapshot` passes `DONE_TITLES` so the titles survive the next recompute. Write the tests first, then the implementation. One commit.

## Precondition

`IssueManager` (`mcp_coder.mcp_workspace_github`) must have `list_sub_issues(parent_number, max_results)`. If it doesn't, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/actions/dependency_chart.py`
- `tests/hub/core/actions/test_dependency_chart.py`
- `src/mcp_coder/hub/ui/chart_dialog.py` (`ChartDialog.on_snapshot` only)
- `tests/hub/ui/test_chart_dialog.py`

## WHAT

```python
def _load_done_titles(ctx: ActionContext, epics: Sequence[IssueKey]) -> None:
    """Merge the sub-issue titles of ``epics`` into ``DONE_TITLES``; no request while paused.

    One ``list_sub_issues`` call per epic. A failure is logged and ends the
    loading: done rows then show ``#N`` without a title.
    """
```

`_chart(ctx, row)`:

1. Compute the payload as today, now passing `DONE_TITLES`.
2. If the payload is not `None`, call `_load_done_titles` for the epics `[k for k in payload.members if k in links.is_parent and issues[k].get("sub_issues") is not None]`.
3. Recompute the payload with `DONE_TITLES` and return it.

`ChartDialog.on_snapshot` passes `DONE_TITLES` to `chart_payload` (import it from `..core.dependency_chart`). Every action's finish publishes a snapshot, so without this the titles the action loaded would be dropped by the next recompute.

Update the `_chart` docstring with the real request count. It no longer says "no GitHub request". Per open epic: one parent-issue fetch (`_fetch_issue` inside `list_sub_issues`) plus one `get_sub_issues` request per page (PyGithub returns 30 per page by default, so 100 sub-issues take 4 pages). The repo lookup is cached (`_get_repository`), so it costs no request after the first use.

## HOW

- `from mcp_coder.mcp_workspace_github import IssueManager` at module level, so tests patch `action_module.IssueManager`.
- `from ..dependency_chart import DONE_TITLES, chart_payload`.
- Repo: `ctx.registry.by_full_name(epic[0])`. Skip epics whose repo isn't configured.
- `logger = logging.getLogger(__name__)`.
- The action stays on the normal action pool. Leave `busy_label` / `long_running` unchanged.

## ALGORITHM

```
if ctx.snapshot.paused_until is not None or not epics: return
found = {}
try:
  for epic in epics:
    repo = ctx.registry.by_full_name(epic[0]);  if repo is None: continue
    issue = ctx.snapshot.issues[epic]
    limit = max(100, issue.get("sub_issues_total") or 0, len(issue.get("sub_issues") or []))
    for sub in IssueManager(repo_url=repo.repo_url).list_sub_issues(epic[1], max_results=limit) or []:
        full = sub.html_url.removeprefix("https://github.com/").split("/issues/")[0]
        found[ctx.registry.canonical_key(full, sub.number) or (full, sub.number)] = sub.title
except Exception: logger.warning(...)      # broad on purpose: a failed fetch only drops titles
DONE_TITLES.update(found)
```

Take the key from `html_url`, not `sub.repository`: reading `repository.full_name` can trigger an extra request.

## DATA

`DONE_TITLES` gains `{(repo, number): title}`. `ActionResult.issues` stays unset; the result is still `ActionResult(ok=True, payload=ChartPayload)`.

## Tests (write first)

In `tests/hub/core/actions/test_dependency_chart.py`, monkeypatch `action_module.IssueManager` with a fake whose `list_sub_issues` returns `SimpleNamespace(number=..., title=..., html_url=...)` and records its calls. An autouse fixture clears `DONE_TITLES` and installs a fake returning `[]`, so no existing test (for example `_chain()`, whose epic has `sub_issues`) makes a real request.

1. An epic with an uncached closed child: the payload's done item has the fetched title, and there is one call per open epic.
2. With `paused_until` set on the snapshot (`make_snapshot(..., paused_until=NOW)`): no call, and the done item has title `""`.
3. `list_sub_issues` raising: the result is still ok and the done item has title `""`.
4. A group without an epic whose `sub_issues` is set: no call.

In `tests/hub/ui/test_chart_dialog.py` (`hub_ui_integration`):

5. `on_snapshot` passes `DONE_TITLES`: with a title in `DONE_TITLES` for an uncached closed child, the recomputed payload's done item carries it (clear `DONE_TITLES` in the test).
