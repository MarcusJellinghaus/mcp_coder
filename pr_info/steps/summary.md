# Summary — #1726 feat(hub): list open PRs that have no issue, as their own rows

## Goal

The hub is issue-centric: a PR shows only in the PR column of its issue row. A PR
without an issue row (quick fix, dependency bump, someone else's PR) is invisible.
Rule after this change: **with View → Pull requests without issue = All, every open
PR of a shown repo is visible** — in its issue's row, or as a row of its own in a
group **Pull requests without issue**, placed after the issue groups. It is never
shown in both.

## Design decisions (from the issue, plus planning choices)

| Topic | Decision |
|---|---|
| Matching | Inverse lookup in `pr_health`: a PR is "in an issue row" iff some selected issue's PR number (`_Entry.last_pr`) equals its number. Every other open PR of a shown repo is a PR-row candidate. |
| Lookup errors | An issue whose lookup fails (`lookup_error` contains `"branch"` / `"pr"`) keeps its last PR number in `_Entry.last_pr`, so its PR does not jump to a PR row. |
| Setting | `hub.json` `prs.unlinked` ∈ `{mine, all, none}`, default `mine`; an invalid value reads as `mine`. Applied in `pr_health` (limits requests); a change refreshes `pr_health`. Mine = author, assignee or requested reviewer is me; `ME` unknown → Mine selects nothing. |
| Favourite PRs | Local favourites (`favourites.local`) may name PR numbers. A favourited PR always gets a row, whatever the setting. The open-PR list is fetched for a repo when the mode is not None **or** the repo has a local-favourite entry that is not an open issue. `pr_health` only collects favourited PRs as candidates (`PrRowData.selected_by` holds at most `unlinked_prs`); `build_pr_rows` adds `local_favourites` from the current settings on every publish and drops a candidate left without a selector, so Add / Remove favourite shows on the next re-publish without a `pr_health` poll. |
| Prune | `prune_local_favourites` drops an entry only when it is not an open issue **and** its repo's open-PR list was fetched without error and lacks the number (`OpenPrs.open_numbers`). |
| `for #N` hint | Branch pattern `(^|/)N[-_]` plus closing references (`PullRequestManager.get_closing_issue_numbers`), restricted to numbers in `snapshot.issues` of the same repo. Computed in `pr_health`; only a Title tooltip line. Closing refs are memoised in the PR memory entry, keyed by the PR's `updated_at`. |
| Health without an issue | `assess_open_pr(pr, ...)` next to `assess_pr`; both share one assessment tail. `PrHealth.issue_number` becomes `int \| None`. Review feedback without an issue = unresolved threads + standing changes-requested reviews only (no watermark, no conversation comments, no `label_events`). |
| Data flow | `pr_health` publishes one global fact `OPEN_PRS: PartKey[OpenPrs]`. `publish.build_snapshot` builds the PR rows from it after `assess_row`, in a new module `pr_rows.py`. |
| Row kind | `RowView.kind: Literal["issue", "pr"] = "issue"`. Issue-only actions (`open_issue`, `refresh_issue`, `history`, so also the Status double-click) do not apply to `kind == "pr"`. |
| PR row content | Repo, `#` (PR number), Title, PR (`#n · flags`, `draft` flag on PR rows only), Assigned to (PR assignees), Author (new column, hidden by default, empty on issue rows); Status, Session, Jenkins, Tasks empty. `selected_by`: `"unlinked_prs"` (within the setting) and/or `"local_favourites"`. |
| Next Action | First match: `resolve conflict` → `fix CI` → `merge` (`merge_ready`) → `review` (author ≠ me and not approved) → `waiting for @<author>` (literal per the issue, also when the author is me). |
| Attention | Dark red for an untrusted PR author / untrusted feedback (same texts as issue rows); otherwise none. |
| Grouping | Group key `PR_GROUP_KEY = ("", -1)`, label `Pull requests without issue`, after the issue groups; Favourites are lifted out of it as usual. Rows inside it are ordered by Next Action precedence, then PR number. Under a column sort the group stays last (`tree_model._sorted`). |
| Highlight | PR rows are never dimmed (`context=False`, finished with `dimmed=False`), also in "Next tasks in groups". |
| View modes | PR rows show in every view mode; the setting alone decides which PRs are listed (planning choice). |
| Tray | PR rows are non-context rows and count; the tray wording stays unchanged (planning choice). |
| `#` column | `ISSUE_COLUMN.double_click = (OPEN_ISSUE.id, OPEN_PR.id)`; the first applicable action runs. |
| Menu | View → Pull requests without issue → Mine / All / None, three exclusive checkable `QAction`s built UI-only in `window_chrome.py`, written with `settings.update("prs.unlinked", …)`. |

## Architectural / design changes

- **Rows are no longer always issues.** `RowView` gains `kind`. A PR row's key is
  `(repo full name, PR number)` via `RepoRegistry.canonical_key`; PRs and issues share
  one number sequence per repo, so keys never clash with issue keys.
- **New publish stage.** After `assess_row`/highlight, `pr_rows.build_pr_rows` turns
  the `OPEN_PRS` global fact into finished `RowView`s. They join `scope_rows` and go
  through the same filter stage. Only issue rows go to the grouper. The PR group is
  appended (`groups.append_pr_group`), then `lift_favourites` runs.
- **`pr_health` becomes per-repo for every shown repo**, not only repos with due
  issues. One `PullRequestCache` per repo serves both issue assessment and PR rows. It
  keeps a second memory (`_pr_memory`) for PR keys, because `_memory` drops every key
  that is not a selected issue.
- **`PrHealth` without an issue.** `issue_number` is optional. `assess_pr` and
  `assess_open_pr` share `_assess_found_pr`. `_failed` names its subject from the health
  (`issue #N` / `PR #N`).
- **Setting → source coupling.** `prs.unlinked` is read by `pr_health`. The engine's
  settings-change callback requests a `pr_health` refresh for that path.
- **UI.** The PR group is pinned last under a sort, and there is a View submenu with
  radio items.

## Files

Created:

- `src/mcp_coder/hub/core/pr_rows.py` — PR-row builder (cells, next action, attention, ordering)
- `src/mcp_coder/hub/core/columns/author.py` — Author column
- `src/mcp_coder/hub/core/favourite_entries.py` — stored `favourites.local` entries (`LOCAL_FAVOURITES_KEY`, `parse_stored`, `clean_local_favourites` moved from `rows/favourites.py`, plus `local_favourite_keys`); no runtime hub imports, so `sources.pr_health` never imports the `rows` package (which loads `sources.pr_health` via `assess`)
- `tests/workflows/pr_health/test_assess_open_pr.py`
- `tests/hub/core/test_favourite_entries.py`
- `tests/hub/core/test_engine_pr_health_refresh.py`
- `tests/hub/core/sources/test_pr_health_settings.py`
- `tests/hub/core/sources/test_pr_health_open_prs.py`
- `tests/hub/core/test_pr_rows.py`
- `tests/hub/core/test_publish_pr_rows.py`
- `tests/hub/core/actions/test_pr_row_actions.py`
- `tests/hub/core/columns/test_pr_row_columns.py`
- `tests/hub/ui/test_pr_rows_ui.py`

Modified:

- `src/mcp_coder/workflows/pr_health/assess.py` — `issue_number` optional, `assess_open_pr`, shared tail, `issue: IssueData | None`
- `src/mcp_coder/workflows/pr_health/checks.py` — narrowing only if mypy needs it
- `src/mcp_coder/hub/core/settings.py` — `DEFAULTS["prs"] = {"unlinked": "mine"}`
- `src/mcp_coder/hub/core/sources/pr_health.py` — setting helper, `_Entry.last_pr`, per-repo restructure, PR rows, `OPEN_PRS`
- `src/mcp_coder/hub/core/engine.py` — refresh `pr_health` on a `prs.unlinked` change
- `src/mcp_coder/hub/core/model.py` — `RowView.kind`
- `src/mcp_coder/hub/core/groups.py` — `PR_GROUP_KEY`, `PR_GROUP_LABEL`, `append_pr_group`
- `src/mcp_coder/hub/core/publish.py` — PR-row stage
- `src/mcp_coder/hub/ui/tree_model.py` — pin the PR group last
- `src/mcp_coder/hub/core/actions/open_issue.py`, `refresh_issue.py`, `issue_history.py` — skip PR rows
- `src/mcp_coder/hub/core/actions/favourites.py` — Add to favourites on PR rows
- `src/mcp_coder/hub/core/rows/favourites.py` — imports the moved names from `favourite_entries`, prune keeps open PR entries
- `src/mcp_coder/hub/core/engine.py`, `tests/hub/conftest.py` — import the moved favourites names from `favourite_entries`
- `tests/hub/core/rows/test_favourites.py` — prune cases for PR entries
- `tests/hub/core/test_engine_local_favourites.py` — favourite toggle on a PR row
- `src/mcp_coder/hub/core/columns/basic.py` — `#` double-click `OPEN_PR`, Title tooltip `for #N`
- `src/mcp_coder/hub/core/columns/__init__.py` — register the Author column
- `src/mcp_coder/hub/ui/window_chrome.py`, `src/mcp_coder/hub/ui/main_window.py` — View submenu
- `tests/hub/core/sources/test_pr_health.py` — `FakeCache.open_prs()` default `[]`
- Docs: `docs/hub/data-model.md`, `docs/hub/data-inventory/row-view.md`, `pr.md`, `work-groups.md`, `hub-memory-and-settings.md`, `docs/hub/architecture.md`, `docs/hub/requirements.md`

## Steps

1. `assess_open_pr` and optional `PrHealth.issue_number`
2. `prs.unlinked` setting and the `pr_health` refresh on change
3. `pr_health` collects PR rows → `OPEN_PRS` global fact
4. `RowView.kind` and the PR-row builder `pr_rows.py`
5. Actions: issue-only actions skip PR rows, favourites on PR rows, prune (before any PR row is published)
6. Publish stage, PR group, pinned last under sort
7. Columns: `#` double-click, `for #N` tooltip, Author column
8. View → Pull requests without issue submenu
9. Docs

## Unit-test filter (used by every step)

```
markers=["not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not integration"]
```
