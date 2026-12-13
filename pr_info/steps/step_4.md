# Step 4 — Merge for PR rows

## LLM prompt

> Read `pr_info/steps/summary.md` (design changes 3–5) and this file (`pr_info/steps/step_4.md`). Implement this step only, test first. Run the project's checks per CLAUDE.md and make one commit for this step.

## WHERE

- `src/mcp_coder/hub/core/sources/open_prs.py` — `PrRowData.same_repo`, helper `is_same_repo`
- `src/mcp_coder/hub/core/sources/pr_health.py` — `_pr_row`, `_load_caches`; re-export `is_same_repo` in `__all__` only if used outside
- `src/mcp_coder/hub/core/assess/pr_cell.py` — `PrCell.mergeable_state`, `PR_SAME_REPO`, `PR_NO_LAUNCH`
- `src/mcp_coder/hub/core/pr_rows.py` — `_pr_cell`, `_row`
- `src/mcp_coder/hub/core/actions/merge.py` — `MERGE_PR`
- `src/mcp_coder/hub/core/actions/__init__.py` — register `MERGE_PR` right after `MERGE`
- Tests: `tests/hub/core/actions/test_merge_pr.py` (new), `tests/hub/core/test_pr_rows.py`, `tests/hub/core/sources/test_pr_health_open_prs.py`

## WHAT

`open_prs.py`:
```python
@dataclass(frozen=True)
class PrRowData:
    ...existing fields...
    same_repo: bool = False
    """The PR's head branch is in the base repo (``head_label`` owner); fork or unknown → False."""

def is_same_repo(pr: OpenPullRequest, owner: str) -> bool
```

`pr_health.py`:
- `_pr_row(...)`: pass `same_repo=is_same_repo(pr, caches.ident.owner)` to `PrRowData`.
- `_load_caches(repo, items, forced)`: `bypass_prs = self._known_prs(forced_keys) | self._forced_pr_rows(repo, forced)`.
- `def _forced_pr_rows(self, repo: RepoRef, forced: frozenset[IssueKey]) -> frozenset[int]` — numbers of the repo's forced keys present in `self._pr_memory`.
- Update the module / `_load_caches` docstrings (forced PR-row keys are bypassed too).

`pr_cell.py`:
```python
class PrCell:  ...; mergeable_state: str | None = None
PR_SAME_REPO: CellKey[bool] = CellKey("pr_same_repo")
"""PR rows only: the PR's head branch is in the base repo."""
PR_NO_LAUNCH: CellKey[bool] = CellKey("pr_no_launch")
"""PR rows only: the hub runs with --no-launch."""
```

`pr_rows.py`:
- `_pr_cell`: with a health, set `mergeable_state=health.mergeable_state`.
- `_row`: add `PR_SAME_REPO.name: data.same_repo`, `PR_NO_LAUNCH.name: ctx.options.no_launch` to the `CellMap`.

`merge.py`:
```python
def _applies_pr(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool
def _run_pr(ctx: ActionContext, row: RowView | None) -> ActionResult

MERGE_PR = Action(
    id="merge_pr", label="Merge", order=71, scope="row",
    applies=_applies_pr, run=_run_pr, inline=False,
    confirm=_confirm, busy_label="merging…", long_running=True,
)
```
`order=71`, not 70: `MERGE` uses 70, and `test_action_flags_and_registration` (`tests/hub/core/actions/test_merge.py`) asserts `orders.count(MERGE.order) == 1` — that test must stay green unchanged.
Update the module docstring: `MERGE_PR` merges a PR row without an issue; no label, comment or issue fact.

## ALGORITHM

```
is_same_repo(pr, owner): label = pr.get("head_label") or ""
  head_owner, sep, _ = label.partition(":")
  return bool(sep) and head_owner.casefold() == owner.casefold()

_applies_pr(row): row and row.kind == "pr"; cell = PR_CELL
  cell.merge_ready and not cell.draft and cell.number and cell.branch and cell.head_sha
  and SOURCE_NAME not in row.stale
  and row.cells.get(PR_SAME_REPO) is True and row.cells.get(PR_NO_LAUNCH) is False

_run_pr(ctx, row):
  if ctx.options.no_launch: return not-ok "merge disabled (--no-launch)"
  ref = registry.by_full_name(row.key[0]); if no row/ref/cell or not _applies_pr: not-ok "nothing to merge"
  force = {SOURCE_NAME: frozenset({row.key})}
  try outcome = run_auto_merge(ref.repo_url, cell.branch, verified_sha=cell.head_sha)
  except Exception as exc: log warning; return not-ok f"merge error: {exc}", refresh, force
  merged = outcome.label_id == "merged"; log info
  return ActionResult(ok=merged, message="merged PR #N" if merged else _message(outcome),
                      refresh=_REFRESH_PR_HEALTH, force=force)
```

## DATA

- `ActionResult` of `MERGE_PR`: `ok`, `message`, `refresh={"pr_health": False}`, `force={"pr_health": frozenset({row.key})}`; never `issues=` or `memory=`.
- The forced key reaches `_load_caches` → its PR number joins `bypass_prs` → new open-PR snapshot, so the merged PR no longer has a row.

## Tests (write first)

- `test_merge_pr.py` (patch `merge_action.run_auto_merge`, as `test_merge.py` does):
  - `applies`: true for a merge-ready same-repo PR row; false for each of: issue row, not merge-ready, draft, missing branch / head SHA, `pr_health` in `stale`, fork (`PR_SAME_REPO` False), `PR_NO_LAUNCH` True.
  - `MERGE_PR.inline is False`; `confirm` returns `Squash-merge PR #N into <base>?`; `MERGE.applies` stays false on PR rows.
  - `run` merged → `ok=True`, message `merged PR #N`, `force` holds the row key, no `issues`; `run_auto_merge` called with `(repo_url, branch, verified_sha=head_sha)`.
  - `run` not merged (e.g. `pr_changed`) → `ok=False`, `_message` text, still forced refresh.
  - `run` raises → `ok=False`, `merge error: …`.
  - `run` with `no_launch` → refused without calling `run_auto_merge`.
  - `MERGE_PR` is in `ACTIONS`; its order (71) differs from `MERGE.order`.
- `test_pr_rows.py`: PR row cells carry `PR_SAME_REPO`, `PR_NO_LAUNCH` (from options) and `PrCell.mergeable_state`.
- `test_pr_health_open_prs.py`:
  - `same_repo` True for `head_label="owner:branch"` (owner in other case too), False for a fork owner and for a missing `head_label`.
  - a forced PR-row key passes its number in `bypass_prs` to `PullRequestCache.load`; a forced key not in `_pr_memory` adds nothing.
