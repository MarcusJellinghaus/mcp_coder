# Step 6 — create_pr phase B as a layered workflow script

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md`.
> Write/adjust the tests first, then the implementation. Behaviour identical. One commit.

## WHERE

- Modified: `src/mcp_coder/workflows/create_pr/post_creation.py` (becomes phase B's step module),
  `src/mcp_coder/workflows/create_pr/core.py` (phase B script replaces `_post_creation_legacy`)
- `.importlinter` (add `mcp_coder.workflows.create_pr.core` to `workflow_scripts`)
- Tests: rewrite `tests/workflows/create_pr/test_post_creation.py`; adjust
  `test_workflow_labels.py`, `test_output_lines.py`, `test_phase_lines.py`, `test_resume.py`
  where they patch phase B collaborators
- Tests that patch `mcp_coder.workflows.create_pr.core.run_post_creation` (deleted here):
  `tests/workflows/create_pr/test_workflow.py` (the `mock_post_creation` fixture, ~line 17),
  `tests/workflows/create_pr/test_failure_handling.py` (~line 113),
  `tests/workflows/test_create_pr_integration.py` (~line 371)

## WHAT

`post_creation.py` (steps; may import git / GitHub):

```python
def start_post_creation(run: RunContext) -> str | None
    # log_step(run.definition, "post_creation"); branch = get_current_branch_name(...)
    # None → logger.error("Could not determine current branch; skipping PR checks")
def check_mergeability_and_ci(run: RunContext, branch: str) -> tuple[str, str | None]
    # renamed from _check_mergeability_and_ci; body unchanged except: takes run, and the
    # branch_moved comment becomes post_branch_moved_notice(run, issue_number=run.issue_number,
    #     stage="Post-creation rebase", llm_detail=None)
def auto_merge_verified(run: RunContext, branch: str, verified_sha: str) -> int
    # run_auto_merge(..., verified_sha=verified_sha); rc = finish_auto_merge(..., from_label_id="pr_creating",
    #     issue_number=run.issue_number, ...); rc 0 → OUTPUT "Create PR workflow completed successfully!"
def skip_auto_merge(run: RunContext) -> None
    # WARNING "Auto-merge skipped: CI not verified green on HEAD; keeping pr-created"
def apply_outcome_label(run: RunContext, label: str) -> int
    # rc = apply_final_label(run.project_dir, "pr_creating", label, run.issue_number)
    # rc → ERROR "Create PR workflow failed: final issue label not applied"; else OUTPUT "... completed successfully!"
def log_label_not_updated(run: RunContext, label: str) -> None
    # update_issue_labels → WARNING "Skipping label update: branch was not linked to an issue"
    # OUTPUT "Post-creation outcome: %s (label not updated)"
def conflict_not_handed_over(run: RunContext) -> int
    # ERROR "PR still has merge conflicts and fix-conflict was not triggered"; return 1
def log_completed(run: RunContext, *, with_warnings: bool) -> int
    # OUTPUT "Create PR workflow completed with warnings" / "... completed successfully!"; return 0
```

`core.py`:

```python
def post_creation_checks(run: RunContext) -> int     # phase B script
def _finish(run: RunContext, label: str) -> int   # final-label rules, part of the script module
```

## HOW

- `core.py` imports `head_sha`, `refresh_if_head_moved` from `workflow_steps.branch` and the
  steps above from `.post_creation`; it no longer imports `mcp_workspace_git`,
  `mcp_workspace_github` or `llm` (contract added in this step).
- `post_creation.py` must not import `create_pr.core`.
- Delete `run_post_creation`, `apply_post_creation_label`, `_post_creation_legacy`.
- The four-argument label call stays in `post_creation.py`, so tests keep patching
  `mcp_coder.workflows.create_pr.post_creation.apply_final_label`.
- All rc values are `int`; the phase B definition has no success label and no end line.

## ALGORITHM

```
def post_creation_checks(run):
    branch = start_post_creation(run)
    if branch is None: return _finish(run, "pr_created")
    head_before = head_sha(run)
    label, verified_sha = check_mergeability_and_ci(run, branch)
    refresh_if_head_moved(run, branch, head_before)
    if run.auto_merge and label == "pr_created":
        if verified_sha: return auto_merge_verified(run, branch, verified_sha)
        skip_auto_merge(run)
    return _finish(run, label)

def _finish(run, label):
    if run.update_issue_labels and run.issue_number is not None: return apply_outcome_label(run, label)
    log_label_not_updated(run, label)
    if label == "merge_conflict": return conflict_not_handed_over(run)
    return log_completed(run, with_warnings=run.update_issue_labels)
```

## DATA

- `check_mergeability_and_ci` returns `(label, verified_sha)`: label in
  `merge_conflict` / `failing_ci` / `pr_created`; sha only when CI was really green on HEAD.
- Phase B crash → `pr_created`, "PR Creation Crashed", issue number from phase A.

## Tests — `tests/workflows/create_pr/test_post_creation.py`

- Mergeability / CI / branch-moved tests (`TestRunPostCreation`, `TestRunPostCreationBranchMoved`):
  call `check_mergeability_and_ci(run, _BRANCH)` with a test `RunContext` (definition
  `PHASE_B`); comment assertions unchanged (heading "## ❌ PR Creation Failed", Stage
  "Post-creation rebase", Reason, Next step); patch `post_issue_comment` at
  `mcp_coder.workflow_steps.notices`.
- Refresh / auto-merge / label tests (`TestRunPostCreationRefresh`, `…Label`, `…AutoMerge`,
  `TestApplyPostCreationLabel`): drive the script `core.post_creation_checks(run)` with the steps
  patched; assert the same order (refresh before merge), labels, log lines and exit codes.
  Patch `get_latest_commit_sha` / `refresh_pr_description` for the HEAD read and refresh at
  `mcp_coder.workflow_steps.branch`, and the CI wait's `get_latest_commit_sha` at
  `post_creation`.
- Tests that patched `mcp_coder.workflows.create_pr.core.run_post_creation`
  (`test_workflow.py` `mock_post_creation`, `test_failure_handling.py`, `test_resume.py`,
  `tests/workflows/test_create_pr_integration.py`) → patch the phase B script
  `mcp_coder.workflows.create_pr.core.post_creation_checks` (the entry point looks it up in
  `core` at call time). It receives the run context, so assertions read
  `call_args.args[0].issue_number` where `test_resume.py:150` read
  `call_args.kwargs["issue_number"]`.
- Tests that patched `post_creation.apply_post_creation_label` or
  `core.get_current_branch_name` for phase B → patch the new steps.
- Re-run `tests/workflows/test_create_pr_integration.py` also with the `git_integration`
  marker (it mixes marked and unmarked tests).
