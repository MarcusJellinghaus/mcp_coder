# Step 5 — Definition and input steps (`definition.py`, `steps.py`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Write the tests first, with the helpers patched where `steps.py` imports
> them, then the code. One commit for this step.

## Precondition

`IssueManager` must have `get_issue_or_raise` and `get_comments_or_raise`
(mcp-workspace#510). If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/definition.py` — new.
- `src/mcp_coder/workflows/analyse_issue/steps.py` — new.
- `tests/workflows/analyse_issue/test_steps.py` — new.

## WHAT

```python
# definition.py
BUSY_LABEL_ID = "issue_analysing"
SUCCESS_LABEL_ID = "issue_your_turn"
ACCEPTED_LABEL_IDS = ("created", "analysed_awaiting_blocker", "issue_analysis_bot",
    "issue_analysing", "issue_your_turn", "issue_analysis_failed",
    "issue_analysis_timeout", "issue_analysis_mcp")
ANALYSE_ISSUE = WorkflowDefinition(display_name="Issue analysis",
    busy_label_id=BUSY_LABEL_ID,
    failure_labels={"general": "issue_analysis_failed",
                    "timeout": "issue_analysis_timeout",
                    "mcp_unavailable": "issue_analysis_mcp"},
    step_texts={})            # abort_report_guard is set in step 6

# steps.py
__all__ = [..., "IssueData"]   # explicit re-export for core.py (mypy strict:
                               # no_implicit_reexport); list every public name
MAX_LINKED_ISSUES = 5

@dataclass(frozen=True)
class LinkedIssues:
    texts: list[str]; unreadable: list[int]; unlisted: list[int]; blockers_unreadable: bool

@dataclass(frozen=True)
class Snapshot:
    branch: str | None; head: str | None; status: tuple[list[str], ...] | None

def claim_issue(project_dir: Path, issue_number: int) -> IssueData | None
def require_trusted_body(run: RunContext, issue: IssueData) -> None
def require_valid_base_branch(run: RunContext, issue: IssueData) -> None
def read_comments(run: RunContext) -> list[CommentData]
def token_user(run: RunContext) -> str
def trusted_logins(run: RunContext) -> frozenset[str]
def require_known_layout(run: RunContext, kind: RunKind) -> None
def read_linked_issues(run: RunContext, issue: IssueData) -> LinkedIssues
def checkout_snapshot(run: RunContext) -> Snapshot
def analyse_with_llm(run, issue, kind, answers, linked) -> AnalysisResult
def build_body(run, issue, kind, draft: str) -> str
```

## HOW

- From `mcp_coder.mcp_workspace_github`: `IssueManager(run.project_dir)`,
  `get_trusted_commenters`,
  `get_authenticated_username(manager.repo_identifier.hostname)`,
  `is_trusted_author`, `BodyTrust`, `GitHubRateLimitError`.
- `evaluate_body_trust` from `mcp_coder.workflow_utils.issue_trust` (not a
  shim export; `parse_base_branch` stays the only new shim export).
- Labels: `load_labels_config(get_labels_config_path())` + `build_label_lookups`
  (`id_to_name`); `update_workflow_label(manager, from_label_id=<current id>,
  to_label_id=BUSY_LABEL_ID, validated_issue_number=n, log_level=OUTPUT)`.
- `get_working_tree_status`, `get_latest_commit_sha`, `get_current_branch_name`
  from `mcp_coder.mcp_workspace_git`.
- Every exception from a read, the trust check or the token-user lookup inside
  `run_workflow` becomes `WorkflowAbort("general", <stage>, <fixed message>)`
  raised `from exc`; never put exception text or issue text in the message.
  LLM exceptions: `WorkflowAbort.from_llm_error(exc, "Analysis ({reason})",
  message="The LLM session failed")`; `AnalysisError` →
  `WorkflowAbort("general", "Analysis", "The draft did not meet the layout rules after the repairs")`.

## ALGORITHM

- `claim_issue` (outside `run_workflow`, never raises `WorkflowAbort`, logs a
  fixed error and returns None on failure): `get_issue_or_raise` → state
  `open` and exactly one status label whose id is in `ACCEPTED_LABEL_IDS` →
  `update_workflow_label(...)` must return True (rate limit error → None) →
  return the issue read.
- `require_trusted_body`: `evaluate_body_trust` (`GitHubRateLimitError` caught);
  anything but `TRUSTED` → abort "The issue body is not from a trusted author; nothing was rewritten".
- `require_valid_base_branch`: `issue.get("base_branch_error")` set → abort
  "The `### Base Branch` section is malformed" (never quote it).
- `require_known_layout`: `RunKind.INVALID` → abort "The Original idea markers are missing or broken".
- `read_linked_issues`: candidates = parent (if `parent["repo"]` equals
  `manager.repo_identifier.full_name`, case-insensitive), then blockers from
  `list_dependencies(full_name, n, "blocked_by")` with the same repo (exception
  → `blockers_unreadable=True`), then `issue_refs(body)`; drop the issue's own
  number, de-duplicate; first `MAX_LINKED_ISSUES` are read, the rest go to
  `unlisted`. Per issue: `get_issue_or_raise` + `evaluate_body_trust ==
  TRUSTED` → text `#N <title or "(title withheld)">\n<body>`; any exception or
  not trusted → `unreadable`.
- `checkout_snapshot`: never raises; failed parts are None
  (`status` None when `success` is False).
- `analyse_with_llm`: title withheld unless the issue author is trusted;
  first run → `split_first_run(body)` gives the recognised sections; call
  `llm.analyse`; log progress at OUTPUT.
- `build_body`: `original = split_first_run(body)[0]` (first run) or
  `original_idea(body)` (later run); `compose_body(draft, original,
  issue.get("base_branch"))`; `base_branch_matches(...)` False → abort
  "The rewritten body would change the base branch; nothing was written".

## DATA

- `claim_issue` → the issue as read at the start (its raw body is the
  comparison text of step 6), or None.

## Tests (write first)

- `claim_issue`: closed, wrong status, two status labels, read error,
  label update False, rate limit → None and no label call where applicable;
  each accepted label → issue returned and `update_workflow_label` called with
  `BUSY_LABEL_ID`.
- `require_trusted_body`: `UNTRUSTED`, `LOOKUP_FAILED`, rate limit → `WorkflowAbort`
  whose message contains no body text.
- `read_comments` / `token_user` errors → `WorkflowAbort` with fixed message.
- `require_valid_base_branch`: `base_branch_error` set → `WorkflowAbort` with
  the fixed text; neither the error text nor the body appears in the message.
  Not set → no abort.
- `require_known_layout`: `RunKind.INVALID` → `WorkflowAbort`; `FIRST` /
  `LATER` → no abort.
- `checkout_snapshot`: each git read failing (exception, or status with
  `success=False`) → that part is None, the others are filled, nothing raised.
- `read_linked_issues`: cross-repo parent and blocker skipped; cap and
  `unlisted`; unreadable and untrusted linked issue listed; blocker list error
  sets the flag and the run continues.
- `analyse_with_llm`: untrusted author → "(title withheld)"; timeout →
  `issue_analysis_timeout` reason; `AnalysisError` → `general`.
- `build_body`: first and later run; mismatching base branch → `WorkflowAbort`.
