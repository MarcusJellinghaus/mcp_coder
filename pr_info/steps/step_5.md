# Step 5 — Dependabot rebase / recreate actions

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 4) and this file (`pr_info/steps/step_5.md`). Step 4 must be done (it adds `PrCell.mergeable_state` and `PR_NO_LAUNCH`); if `PR_NO_LAUNCH` is missing from `src/mcp_coder/hub/core/assess/pr_cell.py`, write one line to `pr_info/.blocked.txt` and stop. Implement this step only, test first. Run the project's checks per CLAUDE.md and make one commit for this step.

## WHERE

- `src/mcp_coder/hub/core/actions/dependabot.py` (new)
- `src/mcp_coder/hub/core/actions/__init__.py` — register both actions after `MERGE_PR`
- Tests: `tests/hub/core/actions/test_dependabot.py` (new)

## WHAT

```python
DEPENDABOT_LOGIN = "dependabot[bot]"
RECREATE_CONFIRM = (
    "Dependabot rebuilds PR #{number} from scratch and drops any commits others pushed to it."
)
_REBASE_STATES = frozenset({"dirty", "behind"})

def _dependabot_cell(row: RowView | None) -> PrCell | None
def _applies_rebase(row, repo, snapshot) -> bool
def _applies_recreate(row, repo, snapshot) -> bool
def _confirm_recreate(row: RowView | None) -> str | None
def _ask(ctx: ActionContext, row: RowView | None, command: str) -> ActionResult
def _run_rebase(ctx, row) -> ActionResult      # _ask(ctx, row, "rebase")
def _run_recreate(ctx, row) -> ActionResult    # _ask(ctx, row, "recreate")

ASK_DEPENDABOT_REBASE = Action(id="ask_dependabot_rebase", label="Ask dependabot to rebase",
    order=72, scope="row", applies=_applies_rebase, run=_run_rebase, busy_label="asking dependabot…")
ASK_DEPENDABOT_RECREATE = Action(id="ask_dependabot_recreate", label="Ask dependabot to recreate",
    order=73, scope="row", applies=_applies_recreate, run=_run_recreate,
    confirm=_confirm_recreate, busy_label="asking dependabot…")
```

HOW: imports `IssueManager` from `mcp_coder.mcp_workspace_github`, `PR_CELL`, `PrCell`, `PR_NO_LAUNCH` from `..assess.pr_cell`, `PR_AUTHOR` from `..pr_rows`. Module docstring: menu only; detection by the PR author login; never pushes to the branch; no refresh because dependabot may ignore the command (users without write access).

## ALGORITHM

```
_dependabot_cell(row): row and row.kind == "pr"
  and (row.cells.get(PR_AUTHOR) or "").casefold() == DEPENDABOT_LOGIN
  and row.cells.get(PR_NO_LAUNCH) is False → row.cells.get(PR_CELL) if its number is set, else None
_applies_rebase: cell and cell.mergeable_state in _REBASE_STATES
_applies_recreate: cell is not None
_ask(ctx, row, command):
  if ctx.options.no_launch: not-ok f"ask dependabot disabled (--no-launch)"
  cell = _dependabot_cell(row); ref = registry.by_full_name(row.key[0]); missing → not-ok "nothing to ask"
  try comment = IssueManager(repo_url=ref.repo_url).add_comment(cell.number, f"@dependabot {command}")
  except Exception as exc: log warning; not-ok f"ask dependabot error: {exc}"
  if not comment.get("id"): not-ok "ask dependabot failed — see hub.log"
    # missing or 0 id = failure: add_comment returns id 0 on a swallowed error,
    # or an empty dict when the repository is unavailable (no KeyError)
  log info; ok f"asked dependabot to {command}"
```

## DATA

`ActionResult(ok, message)` only — no `refresh`, `force`, `issues` or `memory`.

## Tests (write first)

- Rebase applies to a dependabot PR row with `mergeable_state` `"dirty"` or `"behind"`; not with `"clean"`.
- Recreate applies to any dependabot PR row; `confirm` text names the PR number.
- Neither applies to: another author's PR row, an issue row, a row with `PR_NO_LAUNCH` True. Author match is case-insensitive (`Dependabot[bot]`).
- `run` posts `@dependabot rebase` / `@dependabot recreate` on the PR number (patch `IssueManager` in the module); message `asked dependabot to rebase` / `… recreate`; no refresh in the result.
- `add_comment` returning `id == 0` → `ok=False` with `ask dependabot failed — see hub.log`; returning an empty dict `{}` → same failure, no exception; raising → `ok=False`; `no_launch` → refused without a call.
- Both actions are in `ACTIONS`.
