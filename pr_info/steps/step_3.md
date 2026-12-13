# Step 3 — Hand-to-bot right-click actions

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 4, Decisions) and this file.
> Steps 1–2 are done. Implement step 3 only, test first, then make all project
> checks pass. One commit.

## WHERE

- `src/mcp_coder/hub/core/actions/hand_to_bot.py` (new)
- `src/mcp_coder/hub/core/actions/__init__.py` (register after `MERGE`)
- `tests/hub/core/actions/test_hand_to_bot.py` (new)
- `docs/hub/requirements.md` R-50 (add the entries to the context-menu list)

## WHAT

```python
@dataclass(frozen=True)
class _Target:
    internal_id: str   # "merge_conflict" | "failing_ci" | "pr_review_comments"
    action_id: str
    label: str         # menu text
    tail: str          # confirm sentence after the question
    bot: bool          # bot target (71 / 81) vs. human step (91)

BUSY_MESSAGE = "Bot is dispatching — try again in a moment"

def _applies(target: _Target) -> Callable[[RowView | None, RepoName | None, HubSnapshot], bool]
def _confirm(target: _Target) -> Callable[[RowView | None], str | None]
def _run(target: _Target) -> Callable[[ActionContext, RowView | None], ActionResult]
def _result(ok: bool, message: str, key: IssueKey, issue: IssueData, read_at: datetime) -> ActionResult
def _make(target: _Target, order: int) -> Action

HAND_TO_BOT_CONFLICT: Action   # "Hand to bot: resolve merge conflict (→ status-71)"
HAND_TO_BOT_CI: Action         # "Hand to bot: fix failing CI (→ status-81)"
START_REVIEW_FOLLOW_UP: Action # "Start review follow-up (→ status-91)"
```

Confirm tails (issue table):
- 71: "The bot then rebases the branch and resolves the conflict (status-72 while it runs)."
- 81: "The bot then runs the CI fix loop (status-82 while it runs)."
- 91: "This is your step: Launch interactive opens a session with /pr_comment_triage."

## HOW

- `Action(..., scope="row", busy_label="handing over…", long_running=True, confirm=...)`.
- `applies`: issue row (`row.kind == "issue"`), `row.status.internal_id ==
  "pr_created"`, not `row.held`, `PR_CELL` present with
  `escalation_target == target.internal_id`, `pr_health` not in `row.stale`,
  `SESSION_CELL` present and not `no_launch` (as `merge._applies`).
- `confirm`: `f"Change #{n} from {PR_CREATED_LABEL} to {name}? {tail}"`; for a
  bot target with `cell.bot_on` False append
  `f" Launch bot is off for {row.repo_name}: only the scheduled coordinator job picks this up."`.
  `name` from `build_label_lookups(load_labels_config(get_labels_config_path()))["id_to_name"]`.
- `run` imports: `dispatch_lock`, `dispatch_lock_path`, `DispatchLockError`
  (`workflows/coordinator/dispatch_lock.py`); `check_pr_health`,
  `PR_CREATED_LABEL` (`workflows/pr_health/checks.py`); `IssueManager`,
  `RepoIdentifier`, `refresh_issue_in_cache`, `GitHubRateLimitError`
  (`mcp_workspace_github`); `SOURCE_NAME` of `sources/pr_health.py`; `utc_now`.
- Errors caught in `run`: `DispatchLockError` and `GitHubRateLimitError`
  (`_HAND_OVER_ERRORS` tuple). `check_pr_health` handles `BranchLookupError`,
  `ValueError` and `GithubException` itself and returns `{}` (→ "nothing
  escalated — see hub.log"), so they are not caught here. Every other
  exception, including `GithubException` / `ValueError` / `RuntimeError` from
  `refresh_issue_in_cache` (as in `refresh_issue.py`) and any other
  branch-lookup error `check_pr_health` lets through, deliberately propagates
  to `ActionRunner._run`, which logs it and returns `ok=False` with
  `action_error(exc)`.
  Do not import `engine_actions` (circular import through `actions/__init__`).
- `ref.update_issue_labels` is ignored (as the coordinator does).
- `_result` returns `issues={key: Fact(issue, read_at)}`, `memory` stamping
  `refreshed_at`, `force={pr_health: {key}}`, `refresh={pr_health: False}`
  (pattern of `refresh_issue.py`).

## ALGORITHM

```
if no_launch: not ok "hand to bot disabled (--no-launch)"; if not applies or no ref: not ok
try: with dispatch_lock(dispatch_lock_path(), "hub") as lock:
    if not lock.acquired: return not ok BUSY_MESSAGE
    fresh = refresh_issue_in_cache(...); None → not ok, removed_issues={key}
    if PR_CREATED_LABEL not in fresh labels: return _result(False, "#N is no longer status-10 — not changed")
    escalated = check_pr_health(ref.name, {"repo_url": ref.repo_url}, [fresh])
except _HAND_OVER_ERRORS as exc: log; return _result(False, f"hand to bot failed: {exc}") if fresh else not ok
# any other exception propagates to ActionRunner._run (ok=False, action_error)
label = escalated.get(n): None → _result(False, "nothing escalated — see hub.log", fresh)
else _result(True, f"#N → {label}", fresh with PR_CREATED_LABEL replaced by label)
```

## DATA

`ActionResult` as above; status-bar message names the label actually written.

## Tests (write first)

Patch `dispatch_lock`, `dispatch_lock_path`, `refresh_issue_in_cache`,
`IssueManager` and `check_pr_health` in the `hand_to_bot` module namespace.
- `applies`: exactly the action matching `escalation_target` applies; none on
  held rows, other statuses, PR rows, stale `pr_health`, `no_launch` session,
  or `escalation_target is None`.
- `confirm`: exact texts for 71 / 81 / 91; bot-off sentence only for 71 / 81
  with `bot_on` False.
- `run`: `--no-launch` refused; lock not acquired → `BUSY_MESSAGE`, nothing
  read; `DispatchLockError` → not ok; an exception outside the caught
  errors (e.g. `RuntimeError` from `refresh_issue_in_cache`) propagates out
  of `run`; issue gone → `removed_issues`; no longer
  status-10 → not ok, `check_pr_health` not called, fresh issue returned;
  `{}` (also the path of a branch-lookup failure `check_pr_health` swallows)
  → not ok, "nothing escalated — see hub.log", fresh issue returned with its
  labels unchanged, `pr_health` force + refresh; `GitHubRateLimitError` from
  `check_pr_health` → not ok, "hand to bot failed: …", fresh issue returned;
  success → ok, replacement
  labels, message names the written label (also when it differs from the
  menu's target), force + refresh for `pr_health`.
- Actions are registered in `ACTIONS` and have `long_running=True`.
