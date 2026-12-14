# Summary — #1836 feat(hub): issue timeline shows closing PRs opened / merged / closed

## Goal

The History dialog (R-52) shows the PRs that close the issue: rows `PR #N opened`,
`PR #N merged`, `PR #N closed` at their times, each linked to the PR. The data comes
from mcp-workspace's `query_issue_prs` (one GraphQL request). It is fetched in the same
History load as a part of its own and fails on its own, with the note `PRs: PR lookup failed`.

## Architectural / design changes

- **New row type `PrEvent`** (`services/issue_timeline/timeline.py`): a frozen dataclass
  `PrEvent(at, kind, ref, author, url, role="human")`.
  `TimelineRow = Period | StateChange | PrEvent | BuildEntry`.
  - It is a dataclass, not the `IssuePR` NamedTuple. `dataclasses.asdict` keeps a
    NamedTuple, and `json.dumps` would turn it into a list without field names (#1838's generic JSON).
- **`build_timeline(changes, builds, now, *, prs=())`** stays pure and sets the role of
  each PR row:
  - The role is `bot` when the row's time lies in a `bot_busy` period, with the end
    included (`start <= at <= start + duration`). Otherwise it is `human`.
  - Only bot-busy periods are checked, so a bot-busy period wins at a boundary it
    shares with another period.
  - The role never comes from the PR author: the workflow opens PRs with the user's own token.
  - `_attach_builds` stays unchanged; builds keep `[start, end)`.
  - Sort key: `(time, rank)`. Period / close = 0, PR = 1, build = 2, so at equal times
    PR rows come after periods and closes and before builds.
  - PR rows are top-level and have no duration.
- **`IssueTimeline.pr_error: str | None = None`** is added as the last field, so the
  existing positional 5-argument constructions keep working.
- **Loading** (`load.py`):
  - `_github_part` also returns its `IssueManager`, which the PR part reuses. Only one
    manager is built (`constructed == [URL]`).
  - The manager is `None` exactly when the PR lookup is skipped: the engine is paused,
    the manager couldn't be built, or the events call hit a rate limit. The PR part then
    shows the GitHub part's reason.
  - Following the issue literally, other events errors (including `IssueIdentityMismatchError`)
    keep the manager, so the PR lookup still runs.
  - `query_issue_prs` returning `None` → `pr_error = "PR lookup failed"` plus a WARNING log.
  - `pr_events(issue_prs, repo_url)` maps each `IssuePR` to `PrEvent`s:
    - `opened` at `created_at`;
    - `merged` at `merged_at` only when the state is `merged`;
    - `closed` at `closed_at` only when the state is `closed`;
    - a `None` or unparseable time drops that row.
  - URL: `https://<host>/<owner/repo of ref, else this repo>/pull/<N>`.
- **Rendering** (`render.py`):
  - `row_cells` handles `PrEvent` explicitly:
    - Start: the row's time; Duration and Phase empty;
    - Who: `bot`; on `opened` rows `human · <author>`; on `merged` / `closed` rows plain `human`;
    - Details: `PR <ref> <kind>`.
  - A new helper `_row_url(row)` (build console URL / PR URL / `None`) is shared by
    `table_rows` (URL + tooltip) and `timeline_text` (URL suffix). The dialog's
    `_open_item` therefore opens PR rows without any change.
  - `notes()` adds `PRs: <pr_error>`, and its "no history" check also considers `pr_error`.
- **Shim** `mcp_workspace_github`: re-exports `IssuePR`, `IssuePRs`, `query_issue_prs`.
- No tach / import-linter change, no `pyproject.toml` change.

## Files

Modified:
- `src/mcp_coder/mcp_workspace_github.py` — re-exports (step 1)
- `src/mcp_coder/services/issue_timeline/timeline.py` — `PrEvent`, `pr_error`, `build_timeline(prs=)` (step 1)
- `src/mcp_coder/services/issue_timeline/render.py` — `row_cells` PR branch, `_pr_who` (step 1); `_row_url`, notes (step 2)
- `src/mcp_coder/services/issue_timeline/load.py` — PR part, `pr_events` (step 3)
- `src/mcp_coder/hub/ui/history_dialog.py` — module docstring only (step 3)
- `tests/services/issue_timeline/test_timeline.py` (step 1)
- `tests/services/issue_timeline/test_render.py` (steps 1 and 2)
- `tests/services/issue_timeline/test_load.py` (step 3)
- `tests/test_mcp_workspace_github_smoke.py` — `__all__` count 54 → 57 (step 1)
- `tests/test_mcp_workspace_github_exports.py` — `test_issue_prs_names_exported` (step 1)
- `docs/hub/requirements.md` (R-52), `docs/hub/data-model.md` (§4.13),
  `docs/hub/data-inventory/pr.md` (step 3)

Created: none (besides these plan files).

## Steps

1. Shim re-exports, `PrEvent`, `IssueTimeline.pr_error`, `build_timeline(prs=())` with role and sort,
   and the `row_cells` PR branch (keeps mypy green once `PrEvent` joins `TimelineRow`).
2. PR row URLs in the table and text renderers, and the `PRs:` note.
3. Loading of the PR part (`load.py`), docs and the dialog docstring.
