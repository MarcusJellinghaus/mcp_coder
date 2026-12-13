# Step 1 — Update-branch row action (issue and PR rows), shim export, docs

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step** (`pr_info/steps/step_1.md`)
> only. Follow TDD: write `tests/hub/core/actions/test_update_branch.py` first, then the
> implementation. Model the code on `src/mcp_coder/hub/core/actions/merge.py`
> (`_applies_pr`, `_run_pr`, `_confirm`) and
> `src/mcp_coder/hub/core/actions/dependabot.py`, and the tests on
> `tests/hub/core/actions/test_merge_pr.py`, `test_dependabot.py` and
> `test_hand_to_bot.py`. Keep it minimal; do not touch `next_action.py` (step 2).
> Do not pass or assert `inline` on the new action. Run the project's checks and
> produce one commit.

## Precondition

`PullRequestManager.update_branch` and `UpdateBranchResult` must be importable from
`mcp_workspace.github_operations` in `.venv` (they were when this plan was written). If
they are not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/mcp_workspace_github.py` (modify)
- `src/mcp_coder/hub/core/actions/update_branch.py` (new)
- `src/mcp_coder/hub/core/actions/__init__.py` (modify)
- `tests/hub/core/actions/test_update_branch.py` (new)
- `docs/hub/requirements.md` (modify R-43, R-50)

## WHAT

### Shim
Add `UpdateBranchResult` to the `from mcp_workspace.github_operations import (...)` block
and to `__all__` (PR group, next to `MergeResult`).

### `update_branch.py`
Module docstring: what the action does, the row scope, why no rebase variant, why no
dispatch lock (no label write), and that errors such as rate limits propagate to the action
runner.

Imports: `PullRequestManager`, `UpdateBranchResult` from `mcp_coder.mcp_workspace_github`;
`SESSION_CELL`; `PR_CELL`, `PR_NO_LAUNCH`, `PR_SAME_REPO`; `PR_AUTHOR` from `..pr_rows`;
`DEPENDABOT_LOGIN` from `.dependabot`; `SOURCE_NAME` from `..sources.pr_health`;
`Action`, `ActionContext`; `ActionResult`; `HubSnapshot`, `RepoName`, `RowView`.

```python
ERROR_MESSAGE = "Branch update failed — see hub.log"
_REFRESH_PR_HEALTH: Mapping[str, bool] = MappingProxyType({SOURCE_NAME: False})

def _applies(row: RowView | None, repo: RepoName | None, snapshot: HubSnapshot) -> bool: ...
def _confirm(row: RowView | None) -> str | None: ...
def _run(ctx: ActionContext, row: RowView | None) -> ActionResult: ...

UPDATE_BRANCH = Action(
    id="update_branch",
    label="Update branch (merge main in)",
    order=77,
    scope="row",
    applies=_applies,
    run=_run,
    confirm=_confirm,
    busy_label="updating branch…",
)
```
Normal pool: do not set `long_running`. Do not pass `inline`.

### `actions/__init__.py`
Import `UPDATE_BRANCH` and insert it in `ACTIONS` directly after `START_REVIEW_FOLLOW_UP`.

### `docs/hub/requirements.md`
- **R-43**: before the closing sentence "None of them under `--no-launch`.", add:
  "**Update branch (merge main in)** for a same-repo PR that is not a `dependabot[bot]` PR,
  is behind its base and not stale (confirm; GitHub merges the base into the branch at the
  PR's known head SHA, CI runs again, the row's PR health is re-checked)."
- **R-50**: after the Hand to bot sentences (after its "Hidden and refused under
  `--no-launch`."), add: "**Update branch (merge main in)** on a status-10 row whose PR is
  behind its base, not stale and has nothing for the bot to fix (no escalation target):
  after confirmation (\"Merge <base> into the branch of PR #N? CI runs again.\") GitHub
  merges the base into the branch at the PR's known head SHA, and the row's PR health is
  re-checked. No \"update with rebase\": it would force-rewrite the branch and break its
  checkouts. Hidden on held rows; hidden and refused under `--no-launch`."

## HOW

- `ActionRunner` does not re-check `applies` before `run`, so `_run` re-checks `_applies`.
- No `try` around the REST call: `update_branch` maps 404/5xx/network to `error` itself,
  and 401/403/429 / rate limits must reach `ActionRunner._run` (`action_error`).
- The `refused` message already carries GitHub's text with the prefix
  "Update refused (<status>): …" — show it unchanged.

## ALGORITHM

```
_applies:
  cell = row.cells.get(PR_CELL) (row None → False)
  if cell None or cell.mergeable_state != "behind" or not cell.number or not cell.head_sha
     or SOURCE_NAME in row.stale: False
  if row.kind == "issue": status pr_created and not row.held and cell.escalation_target is None
                          and session cell present and not session.no_launch
  if row.kind == "pr": PR_SAME_REPO is True and PR_NO_LAUNCH is False
                       and (PR_AUTHOR or "").casefold() != DEPENDABOT_LOGIN
  else False

_run:
  if ctx.options.no_launch: ActionResult(ok=False, message="update branch disabled (--no-launch)")
  cell, ref = PR cell, ctx.registry.by_full_name(row.key[0]); if any missing or not _applies → ok=False "nothing to update"
  result = PullRequestManager(repo_url=ref.repo_url).update_branch(cell.number, expected_head_sha=cell.head_sha)
  log one line (warning if outcome == "error", else info): repo, PR, head SHA, outcome, status, message
  if outcome == "error": ActionResult(ok=False, message=ERROR_MESSAGE)
  accepted = outcome == "accepted"
  ActionResult(ok=accepted, message=f"Branch update started for PR #{n}" if accepted else result["message"],
               refresh=_REFRESH_PR_HEALTH, force={SOURCE_NAME: frozenset({row.key})})
```

`_confirm`: `None` without a PR cell; else
`f"Merge {cell.base_branch or 'its base branch'} into the branch of PR #{cell.number}? CI runs again."`

## DATA

- `UpdateBranchResult` (TypedDict): `outcome` (`"accepted" | "refused" | "error"`),
  `message: str`, `status: int | None`.
- `ActionResult` per outcome:

| outcome | ok | message | refresh / force |
|---|---|---|---|
| accepted | True | `Branch update started for PR #N` | `{pr_health: False}` / `{pr_health: {row.key}}` |
| refused | False | GitHub's message as returned | same as accepted |
| error | False | `Branch update failed — see hub.log` | none |

## Tests (`tests/hub/core/actions/test_update_branch.py`, written first)

Builders: an issue-row `_issue_row(**overrides)` (status `pr_created` from the real label
catalogue, PR cell `PrCell(number=7, head_sha=SHA, base_branch="main",
mergeable_state="behind")`, a session cell with `no_launch=False`, as in
`test_hand_to_bot.py`) and a PR-row `_pr_row(**overrides)` (`kind="pr"`, PR cell as above,
`PR_SAME_REPO=True`, `PR_NO_LAUNCH=False`, `PR_AUTHOR="alice"`, as in `test_merge_pr.py` /
`test_dependabot.py`). A fake manager patched over `PullRequestManager` in the action module
(import the module as `update_branch_action`) records `repo_url`, `pr_number` and
`expected_head_sha` and returns a scripted `UpdateBranchResult`.

1. `applies` on issue rows — one parametrized table: true for the base row; false for
   held, stale `pr_health`, `escalation_target="failing_ci"`, session `no_launch=True`,
   no session cell, no PR cell, `mergeable_state="dirty"`, no `head_sha`, status not
   `pr_created`. `applies(None, ...)` is false.
2. `applies` on PR rows — one parametrized table: true for the base row; false for a fork
   (`PR_SAME_REPO=False`), author `dependabot[bot]` and `Dependabot[Bot]`,
   `PR_NO_LAUNCH=True`, stale `pr_health`, `mergeable_state="clean"`.
3. `run` sends `expected_head_sha` = the cell's head SHA and the PR number.
4. Outcomes × row kinds (parametrized): `accepted` → `ok=True`, "Branch update started for
   PR #7", `refresh == {SOURCE_NAME: False}`, `force == {SOURCE_NAME: frozenset({row.key})}`;
   `refused` (message "Update refused (422): expected head sha didn't match") → `ok=False`,
   that message unchanged, same refresh / force; `error` (empty message) → `ok=False`,
   `ERROR_MESSAGE`, empty `refresh` and `force`. Do not assert that the row state changed.
5. `run` with `HubOptions(no_launch=True)` → `ok=False`, the manager is not called.
6. Confirm text: names `main` and PR #7; with `base_branch=None` it names
   "its base branch".
7. Registration: `UPDATE_BRANCH in ACTIONS`, `order == 77` and unique among `ACTIONS`,
   index directly after `start_review_follow_up`, `long_running is False`,
   `scope == "row"`.

## Commit

`feat(hub): add Update branch (merge main in) for behind PRs`
