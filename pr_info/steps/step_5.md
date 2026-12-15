# Step 5 — create_pr phase A as a layered workflow script

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Write/adjust the tests first, then the implementation. Phase B keeps today's behaviour in
> this step (temporary script in `core.py`, replaced in step 6). One commit.

## WHERE

- New: `src/mcp_coder/workflows/create_pr/definition.py`, `src/mcp_coder/workflows/create_pr/steps.py`
- Modified: `src/mcp_coder/workflows/create_pr/core.py`, `helpers.py`, `pre_creation.py`
- Tests: new `tests/workflows/create_pr/test_steps.py`; adjust `test_workflow.py`,
  `test_failure_handling.py`, `test_workflow_labels.py`, `test_resume.py`,
  `test_output_lines.py`, `test_phase_lines.py`, `test_workflow_helpers.py`, `conftest.py`,
  `tests/workflows/test_create_pr_integration.py`

## WHAT

`create_pr/definition.py`:

```python
FAILURE_LABELS = {"general": "pr_creating_failed", "timeout": "pr_creating_timeout",
                  "mcp_unavailable": "pr_creating_mcp"}
STEP_TEXTS = {
    "resume": f"{PR_CREATION_LABEL}: PR #{{number}} already exists - resuming at post-creation checks",
    "prerequisites": f"{PR_CREATION_LABEL} step 1/5: Checking prerequisites...",
    "summary": f"{PR_CREATION_LABEL} step 2/5: Generating PR summary...",
    "create": f"{PR_CREATION_LABEL} step 5/5: Creating pull request...",
    "post_creation": f"{PR_CREATION_LABEL}: post-creation checks",
}
@dataclass(frozen=True)
class PhaseAResult:
    issue_number: int | None
PHASE_A = WorkflowDefinition(display_name="PR Creation", busy_label_id="pr_creating",
    failure_labels=FAILURE_LABELS, step_texts=STEP_TEXTS)
PHASE_B = replace(PHASE_A, crash_label_id="pr_created")
```

`create_pr/steps.py`:

```python
# entry-point steps (run before the runtime; never raise WorkflowAbort)
def linked_issue(run: RunContext) -> int | None          # validate_branch_issue_linkage + INFO "Branch linked to issue #N" / WARNING "Branch not linked to any issue"
def open_pr_number(run: RunContext) -> int | None        # _find_open_pr(...)["number"] or None
def issue_from_pr(run: RunContext, pr_number: int) -> int | None   # _resolve_issue_from_pr
# phase A steps
def log_resume(run: RunContext, pr_number: int) -> None  # log_step(..., "resume", number=pr_number)
def has_pr_info(run: RunContext) -> bool                 # (run.project_dir / "pr_info").exists()
def require_clean_tree(run: RunContext) -> None          # check_git_clean else WorkflowAbort("general", "resume_cleanup", "Working tree is not clean")
def cleanup_commit_push(run: RunContext) -> None         # _cleanup_commit_push; failure → WorkflowAbort("general", stage, message)
def require_prerequisites(run: RunContext) -> None       # log_step "prerequisites"; fail → ERROR "Prerequisites check failed" + WorkflowAbort("general", "prerequisites", "Prerequisites check failed")
def rebase_if_behind(run: RunContext) -> None            # _rebase_if_needed(run.project_dir)
def generate_summary(run: RunContext) -> tuple[str, str] # log_step "summary"; generate_pr_summary(...)
def open_pull_request(run: RunContext, title: str, body: str) -> int   # returns PR number
def assign_pr(run: RunContext, pr_number: int) -> None   # _add_pr_assignee_best_effort
```

`create_pr/core.py`:

```python
def create_pr(run: RunContext, *, existing_pr: int | None) -> PhaseAResult   # phase A script
def run_create_pr_workflow(project_dir, provider, mcp_config=None, settings_file=None,
                           update_issue_labels=False, post_issue_comments=False,
                           auto_merge=False) -> int                       # signature unchanged
```

## HOW

- `generate_summary`: `except Exception as e:` → `logger.error(f"Failed to generate PR summary: {e}")`,
  `raise WorkflowAbort.from_llm_error(e, "summary_generation") from e`
  (timeout → `pr_creating_timeout`, MCP → `pr_creating_mcp` with the MCP formatter message,
  auth / other → `pr_creating_failed`, message `str(e)`).
- `open_pull_request`: `log_step "create"`; `body = ensure_closing_reference(body, run.issue_number)`
  when the issue is known; `create_pull_request(...)`; on failure `logger.error(msg)` and
  `WorkflowAbort("general", "pr_creation", pr_error or "Failed to create pull request")`;
  on success log OUTPUT "PR #%s: %s" and "PR URL: %s (%s → %s)" exactly as today.
- Failed comment = runtime default: Stage (snake_case ids) / Error / Elapsed from
  `run.start_time` (taken in the entry point before the linkage lookup); no Category,
  no `failed_parts`.
- Temporary phase B (replaced in step 6): module-level `_post_creation_legacy(run) -> int` in
  `core.py` with today's `phase_b` body, reading `run.issue_number` / flags; run under `PHASE_B`.
  `core.py` joins the import contract only in step 6.
- Delete `helpers.handle_create_pr_failure`, `core._handle_create_pr_failure`, the nested
  `fail()`, `phase_a()`, and `pre_creation._resume_cleanup`. `helpers.py` keeps only
  `PR_CREATION_LABEL`.

## ALGORITHM

Entry point:

```
log INFO start lines
run = RunContext(..., issue_number=None, start_time=time.time(), definition=PHASE_A, auto_merge=auto_merge)
run = replace(run, issue_number=linked_issue(run))
pr = open_pr_number(run)
if pr is not None and update_issue_labels and run.issue_number is None: run = replace(run, issue_number=issue_from_pr(run, pr))
rc, result = run_workflow_result(run, partial(create_pr, existing_pr=pr)); if rc: return rc
issue = result.issue_number if isinstance(result, PhaseAResult) else run.issue_number
return run_workflow(replace(run, definition=PHASE_B, issue_number=issue), _post_creation_legacy)
```

Phase A script:

```
if existing_pr is not None:
    log_resume(run, existing_pr)
    if has_pr_info(run): require_clean_tree(run); cleanup_commit_push(run)
    return PhaseAResult(run.issue_number)
require_prerequisites(run); rebase_if_behind(run)
title, body = generate_summary(run); cleanup_commit_push(run)
pr_number = open_pull_request(run, title, body); assign_pr(run, pr_number)
issue = run.issue_number
if run.update_issue_labels and issue is None: issue = issue_from_pr(run, pr_number)
return PhaseAResult(issue)
```

## DATA

- `PhaseAResult(issue_number)` — not an `int`, so the runtime treats it as success (no label,
  no end line, rc 0) and returns it via `run_workflow_result`.
- `run_create_pr_workflow` and every new function: C901 ≤ 15.

## Tests

- `tests/workflows/create_pr/test_steps.py`: each raising step's reason / stage / message;
  `generate_summary` maps timeout / MCP / auth / other exceptions; `open_pull_request`
  closing reference only with a known issue; entry-point steps never raise.
- `test_failure_handling.py`: delete the 3 tests for the dead PR fields; rewrite
  `test_basic_failure_comment` and `test_comment_with_elapsed_time` against the
  runtime-built comment (patch `mcp_coder.workflow_utils.failure_handling.handle_workflow_failure`,
  read `call.args[0]` / `call.args[1]`).
- Every `@patch("…create_pr.core._handle_create_pr_failure")` (test_workflow ×5,
  test_failure_handling, test_workflow_labels ×1, test_resume) → patch
  `mcp_coder.workflow_utils.failure_handling.handle_workflow_failure` and assert
  `failure.category` / `stage` / `message`; crash vs deliberate told apart by category
  (`pr_creating_failed` "Crashed" heading vs "Failed") — e.g. `test_safety_net_skipped_on_normal_failure`.
- Re-point patches of functions now called from `steps.py` (`check_prerequisites`,
  `generate_pr_summary`, `_rebase_if_needed`, `_find_open_pr`, `create_pull_request`,
  `validate_branch_issue_linkage`, `_cleanup_commit_push`, `_resolve_issue_from_pr`,
  `_add_pr_assignee_best_effort`, `check_git_clean`, `detect_base_branch`, …) to
  `mcp_coder.workflows.create_pr.steps.<name>`.
- Must still pass: `test_issue_from_closing_refs_used_by_phase_b`; step lines matching
  `SECTION_PATTERN`; phase lines unchanged.
- Run `tests/workflows/test_create_pr_integration.py` also with the `git_integration` marker.
