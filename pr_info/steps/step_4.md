# Step 4 — Convert `create_plan` to a layered workflow script

## LLM prompt

> Read `pr_info/steps/summary.md` (design, rules, accepted deviations), then implement
> `pr_info/steps/step_4.md`. Steps 1–3 (`WorkflowAbort`, `workflow_utils/runtime.py`,
> `workflow_steps.commit.require_formatter_config`) are done. Update the tests first
> (they describe the new structure), then convert the code. Keep every stage, message,
> log and step text byte-identical to today's `core.py` / `prompts.py` unless the
> summary lists the deviation. Finish with all checks passing (mypy, ruff, pytest and
> `mcp__mcp-tools-py__run_lint_imports_check`; the new `workflow_scripts` contract
> must pass); one commit.

## WHERE

- `src/mcp_coder/workflows/create_plan/definition.py` (new)
- `src/mcp_coder/workflows/create_plan/steps.py` (new)
- `src/mcp_coder/workflows/create_plan/core.py` (rewrite)
- `src/mcp_coder/workflows/create_plan/prompts.py` (modify)
- `src/mcp_coder/workflows/create_plan/prerequisites.py` (remove `update_success_label`)
- `src/mcp_coder/workflows/create_plan/__init__.py` (drop `_handle_workflow_failure`)
- `src/mcp_coder/workflows/create_plan/constants.py` (delete)
- `.importlinter` (new contract)
- `tests/workflows/create_plan/` (new `conftest.py`, `test_definition.py`, `test_steps.py`; edits listed below)

## WHAT

### `definition.py`

```python
PLAN_CREATION_LABEL = "Plan creation"   # prefixes the step lines and the plan commit message

def success_label(project_dir: Path) -> str          # "plan_review_bot" if get_repo_flag(project_dir, "auto_review_plan") else "plan_review"
def failed_parts(run: RunContext, reason: str) -> CommentParts   # ([], diff-stat section or None); ignores reason
def end_line(result: object, elapsed: float) -> str  # "Create plan workflow completed successfully in {format_elapsed_time(elapsed)}!"

CREATE_PLAN = WorkflowDefinition(
    display_name="Planning",
    busy_label_id="planning",
    failure_labels={
        "general": "planning_failed",
        "timeout": "planning_llm_timeout",
        "mcp_unavailable": "planning_mcp",
        "prereq": "planning_prereq_failed",
    },  # other reasons (e.g. "auth") fall back to planning_failed
    step_texts={
        "prerequisites": f"{PLAN_CREATION_LABEL} step 1/7: Validating prerequisites...",
        "branch": f"{PLAN_CREATION_LABEL} step 2/7: Managing branch...",
        "pr_info": f"{PLAN_CREATION_LABEL} step 3/7: Setting up pr_info/ directory structure...",
        "analysis": f"{PLAN_CREATION_LABEL} step 4/7: Running initial analysis for issue #{{number}} '{{title}}'...",
        "simplification": f"{PLAN_CREATION_LABEL} step 5/7: Running simplification review...",
        "plan": f"{PLAN_CREATION_LABEL} step 6/7: Generating implementation plan...",
        "validation": f"{PLAN_CREATION_LABEL} step 7/7: Validating output files...",
    },
    success_label_id=success_label,
    failed_parts=failed_parts,
    end_line=end_line,
)
```

`failed_parts` section text, exactly as today:
`f"### Uncommitted Changes\n```\n{diff_stat}\n```"` when `get_diff_stat(project_dir)`
is non-empty, else `None`. The step texts are f-strings over `PLAN_CREATION_LABEL`;
the `log_step` fields of step 4 are escaped (`{{number}}`, `{{title}}`) so they stay
`str.format` fields, and the rendered lines are byte-identical to today's. Imports: `get_repo_flag` (`utils.repo_config`),
`get_diff_stat`, `format_elapsed_time`, `CommentField` (`failure_handling`),
`RunContext`, `WorkflowDefinition`, `CommentParts` (`runtime`).

### `steps.py`

```python
from .definition import PLAN_CREATION_LABEL   # one source for the label; prefixes the commit message

def require_clean_tree(run: RunContext) -> None
def require_issue(run: RunContext) -> IssueData
def checkout_issue_branch(run: RunContext, issue: IssueData) -> None
def require_formatter_config(run: RunContext) -> None
def create_pr_info(run: RunContext) -> None
def plan_with_llm(run: RunContext, issue: IssueData) -> None
def require_plan_files(run: RunContext) -> None
def commit_and_push(run: RunContext, message: str) -> None
```

Each documents `Raises: WorkflowAbort` (DOC501). Texts per step (copy from today's
`core.py`; all reasons `prereq` unless stated):

| Step | Step line | Abort (reason, stage, message) and the `logger.error` before it |
|---|---|---|
| `require_clean_tree` | `prerequisites` | `ValueError` from `is_working_directory_clean(project_dir, ignore_files=DEFAULT_IGNORED_BUILD_ARTIFACTS)` → stage `"Prerequisites (git working directory not clean)"`, message `str(e)`; not clean → same stage, `"Git working directory is not clean"` (no `logger.error`, as today) |
| `require_issue` | – | `check_prerequisites(project_dir, issue_number)` fails, or `issue_number is None` → `logger.error("Prerequisites validation failed")`, stage `"Prerequisites (issue not found)"`, `f"Issue #{run.issue_number} not found or prerequisites failed"`; returns the `IssueData` |
| `checkout_issue_branch` | `branch` | logs `"Using base branch from issue: %s"` (INFO) when `issue.get("base_branch")`; calls `manage_branch(project_dir, issue["number"], issue["title"], base_branch=base_branch)`; `BaseBranchMissingError` → `logger.error("%s", e)`, stage `"Branch management (base branch missing)"`, `str(e)`; `None` → `logger.error("Branch management failed")`, stage `"Branch management (branch creation failed)"`, `"Failed to create or checkout branch"` |
| `require_formatter_config` | – | `commit.require_formatter_config(run, reason="prereq", stage="Prerequisites (formatter config)")` |
| `create_pr_info` | `pr_info` | `check_pr_info_not_exists` false → `logger.error("pr_info/ directory already exists. Please clean up before creating a new plan.")`, stage `"Workspace setup (pr_info/ already exists)"`, `"pr_info/ directory already exists"`; `create_pr_info_structure` false → `logger.error("Failed to create pr_info/ directory structure")`, stage `"Workspace setup (directory creation failed)"`, `"Failed to create pr_info/ directory structure"` |
| `plan_with_llm` | – (prompt chain logs 4–6) | `run_planning_prompts(project_dir, issue, provider, mcp_config, settings_file)`; aborts come from the chain |
| `require_plan_files` | `validation` | `validate_output_files` false → `logger.error("Output files validation failed")`, reason `general`, stage `"Output validation"`, `"Required output files not found"` |
| `commit_and_push` | – | see ALGORITHM; reason `general`, stage `"Commit & push"` |

Step lines are logged with `log_step(run.definition, "<key>")` as the step's first
action (before the check it opens), exactly where today's line was.

### `core.py`

```python
def create_plan(run: RunContext) -> None          # the 9-line script in summary.md
def run_create_plan_workflow(
    issue_number: int, project_dir: Path, provider: str,
    mcp_config: str | None = None, settings_file: str | None = None,
    update_issue_labels: bool = False, post_issue_comments: bool = False,
) -> int                                           # signature unchanged
```

`core.py` imports only `logging`, `time`, `pathlib.Path`, `runtime` (`RunContext`,
`run_workflow`), `.definition` (`CREATE_PLAN`) and `.steps`. Both `noqa: C901`
comments go; no `body` closure.

### `prompts.py`

```python
def run_planning_prompts(project_dir, issue_data, provider, mcp_config=None, settings_file=None) -> None
```

## HOW

- `prompts.py`:
  - delete `_prompt_failure`; each `except Exception as e:` keeps its
    `logger.error(f"Error executing prompt N: {e}")` and then
    `raise WorkflowAbort.from_llm_error(e, "Prompt N ({reason})") from e`;
  - each empty-response `return (False, WorkflowFailure(...))` becomes
    `raise WorkflowAbort("general", "Prompt N (empty response)", "Prompt returned empty response")`
    (inside the `try`: `WorkflowAbort` is a `BaseException`, so the `except Exception`
    below does not reclassify it — say so in a short comment at the first one);
  - the missing-session failure becomes
    `raise WorkflowAbort("general", "Prompt 2 (no session to resume)", <same message>)`;
  - step lines: `log_step(CREATE_PLAN, "analysis", number=issue_data["number"], title=issue_data["title"])`,
    `log_step(CREATE_PLAN, "simplification")`, `log_step(CREATE_PLAN, "plan")`;
  - final `return (True, None)` goes (implicit `None`); docstring `Returns:` replaced by
    `Raises: WorkflowAbort`;
  - drop now-unused imports (`WorkflowFailure`, `format_mcp_unavailable_message`,
    `llm_failure_reason`, `McpServersUnavailableError`, `OUTPUT`, `.constants`).
- `prerequisites.py`: delete `update_success_label` and the now-unused imports
  `get_repo_flag`, `apply_final_label`. Update the `check_prerequisites` docstring note
  ("checked by the orchestrator in `run_create_plan_workflow`") to name
  `steps.require_clean_tree`.
- `__init__.py`: remove `_handle_workflow_failure` from the import and `__all__`.
- `steps.py` imports the shared step as a module
  (`from mcp_coder.workflow_steps import commit`) to avoid a name clash with its own
  `require_formatter_config`; `format_best_effort` is imported by name.
- No import cycle: `definition` imports nothing from `steps` / `prompts`; `prompts`
  and `steps` import `definition`.
- Entry point: `start_time = time.time()` first, then the three existing
  `logger.info` lines ("Starting create plan workflow for project: …",
  "GitHub issue number: …", "LLM provider: …"), then build `RunContext` and
  `return run_workflow(run, create_plan)`.
- `.importlinter`: add after `argparse_free_logic`:

```ini
# -----------------------------------------------------------------------------
# Contract: Workflow Scripts
# -----------------------------------------------------------------------------
# A workflow script holds step order and business decisions only; it never calls
# git, GitHub, the LLM or a subprocess itself. Its steps below legitimately do,
# so only direct imports are checked. See docs/architecture/workflows.md.
# -----------------------------------------------------------------------------
[importlinter:contract:workflow_scripts]
name = Workflow Scripts
type = forbidden
source_modules =
    mcp_coder.workflows.create_plan.core
forbidden_modules =
    mcp_coder.mcp_workspace_git
    mcp_coder.mcp_workspace_github
    mcp_coder.mcp_workspace
    mcp_coder.llm
    mcp_coder.utils.git_utils
    mcp_coder.utils.subprocess_runner
    mcp_coder.utils.subprocess_streaming
    mcp_workspace
    subprocess
allow_indirect_imports = True
```

## ALGORITHM

```
commit_and_push(run, message):
    logger.info("Committing generated plan...")
    format_best_effort(run.project_dir, "plan commit")
    with log_phase("plan_commit") as phase:
        result = commit_all_changes(f"{PLAN_CREATION_LABEL}: {message}", run.project_dir)
        if not result["success"]: phase.fail()
    if not result["success"]: error = result.get("error") or "unknown error"; logger.error(f"Commit failed: {error}"); raise WorkflowAbort("general", "Commit & push", f"Commit failed: {error}")
    logger.info(f"Committed with hash: {result['commit_hash']}"); logger.info("Pushing changes to remote...")
    same block for git_push with phase "plan_push", "Push failed: …"; then logger.info("Successfully pushed changes to remote")
```

The abort is raised after the `with log_phase` block has closed.

## DATA

- `require_issue` returns `IssueData`; all other steps return `None`.
- `run_create_plan_workflow` returns `0` / `1` exactly as today.

## Tests (update first)

Constants used below: `_STEPS = "mcp_coder.workflows.create_plan.steps"`,
`_DEF = "mcp_coder.workflows.create_plan.definition"`,
`_RT = "mcp_coder.workflow_utils.runtime"`,
`_FH = "mcp_coder.workflow_utils.failure_handling"`,
`_SHARED = "mcp_coder.workflow_steps.commit"`.

- **New `tests/workflows/create_plan/conftest.py`**: one autouse fixture patching
  `f"{_FH}._branch_head"` → `("feature-branch", "abc1234")` and
  `f"{_DEF}.get_diff_stat"` → `""`, so failure comments never call real git. Tests that
  patch these themselves still win (inner patch).
- **Patch targets everywhere**: `f"{_CORE}.<name>"` → `f"{_STEPS}.<name>"` for
  `is_working_directory_clean`, `check_prerequisites`, `manage_branch`,
  `check_pr_info_not_exists`, `create_pr_info_structure`, `run_planning_prompts`,
  `validate_output_files`, `format_best_effort`, `commit_all_changes`, `git_push`;
  `check_formatter_config` → `f"{_SHARED}.check_formatter_config"`;
  `f"{_CORE}._handle_workflow_failure"` → `f"{_FH}.handle_workflow_failure"`;
  `f"{_PREREQ}.get_repo_flag"` → `f"{_DEF}.get_repo_flag"`;
  `f"{_PREREQ}.apply_final_label"` → `f"{_RT}.apply_final_label"`.
- **Prompt chain mocks**: `return_value=(True, None)` → `return_value=None`;
  `return_value=(False, failure)` → `side_effect=WorkflowAbort(reason, stage, message)`
  (e.g. `WorkflowAbort("timeout", "Prompt 2 (timeout)", "LLM request timed out after 600s")`).
- **New `tests/workflows/create_plan/test_definition.py`** (mirrors `definition.py`;
  calls the module functions directly):
  - `failed_parts`: the two diff-stat cases moved from `test_failure_handling.py`,
    with `f"{_DEF}.get_diff_stat"` patched — a stat gives
    `([], "### Uncommitted Changes\n```\n<stat>\n```")`; `""` gives `([], None)`;
    the reason argument does not change the result;
  - `success_label`: parametrized on `f"{_DEF}.get_repo_flag"` → `True` gives
    `"plan_review_bot"`, `False` gives `"plan_review"`; called with
    `(project_dir, "auto_review_plan")`;
  - `end_line(None, 65.0) == "Create plan workflow completed successfully in 1m 5s!"`;
  - `CREATE_PLAN.step_texts` render today's seven lines byte-identically (step 4 via
    `.format(number=123, title="T")`) and each matches `SECTION_PATTERN`.
- **New `tests/workflows/create_plan/test_steps.py`** (mirrors `steps.py`; calls each
  step directly with a `RunContext` over `CREATE_PLAN`, `issue_number=123`, helpers
  patched at `f"{_STEPS}.<name>"`):
  - one parametrized failure table, one row per abort in the step table above
    (helper return value / side effect → `pytest.raises(WorkflowAbort)` with the
    listed `reason`, `stage`, `message`);
  - success rows: `require_issue` returns the patched `IssueData`; the other steps
    return `None`;
  - `checkout_issue_branch` calls `manage_branch(project_dir, 123, "Test Issue",
    base_branch=<value>)` and logs "Using base branch from issue" only when set;
  - `require_issue` with `issue_number=None` aborts without calling
    `check_prerequisites`;
  - `commit_and_push`: commit message `"Plan creation: <message>"`; a failed commit
    raises after the `plan_commit` phase ended with status `error` and never calls
    `git_push`;
  - `require_formatter_config` calls the shared step with
    `reason="prereq", stage="Prerequisites (formatter config)"`.
  End-to-end workflow tests stay in the existing files; `test_steps.py` covers the
  step contract per function.
- `test_failure_handling.py`:
  - delete `TestFailureComment` and `TestHandleWorkflowFailure`; their two diff-stat
    cases move to `test_definition.py`. `test_no_elapsed_time_when_none` has no
    equivalent and goes (the generic comment cases are covered by
    `tests/workflow_utils/test_runtime.py`);
  - keep one end-to-end deliberate-failure test (replaces `test_general_failure_comment`
    and `test_calls_shared_handler_with_correct_args`): drive `run_create_plan_workflow`
    to the output-validation failure (`f"{_STEPS}.validate_output_files"` → `False`),
    patch `f"{_FH}.handle_workflow_failure"` and assert on the recorded call: the
    comment (`call_args.args[1]`) starts with `"## ❌ Planning Failed\n"` and contains
    no `Category` line, and `call_args.kwargs["from_label_id"] == "planning"`. This
    pins the `CREATE_PLAN` wiring of the failure comment, which the runtime tests
    (fake definition) do not;
  - `TestFailureHandling`: assertions on `call_args[0][0]` (category, stage, message,
    `elapsed_time is not None`) and `call_args.kwargs["issue_number"]` stay;
    `test_handler_called_when_flags_false` reads the flags from
    `call_args.kwargs["update_issue_labels"]` / `["post_issue_comments"]`.
- `test_main.py`: `planning_prompts_rv` parameter becomes
  `planning_prompts_effect: BaseException | None = None` (`side_effect`); the
  `mock_prompts` / `mock_manage` / commit-message assertions stay as they are.
- `test_formatting.py`: attach the `_FH.handle_workflow_failure` mock as
  `"handle_workflow_failure"` and read the failure from `call_args.args[0]`;
  `monkeypatch.setattr(core, "format_best_effort", …)` → `steps`.
- `test_guard_net.py`, `test_phase_lines.py`, `test_success_label_gate.py`: patch
  targets only. `test_success_label_gate` keeps
  `mock_apply.assert_called_once_with(tmp_path, "planning", "plan_review", 123)`.
- `test_output_lines.py`: patch targets; the clock fixture patches both
  `f"{_CORE}.time"` (returns `_START`) and `f"{_RT}.time"` (returns `_END`); the
  expected OUTPUT lines are unchanged.
- `test_prompts.py`, `test_plan_prompt_slots.py`: success → `result is None`;
  failures → `with pytest.raises(WorkflowAbort) as exc:` and assert
  `exc.value.reason` (`planning_failed` → `"general"`, `planning_llm_timeout` →
  `"timeout"`, `planning_mcp` → `"mcp_unavailable"`), `.stage`, `.message` as before.
- `test_prompt_failure_auth.py`: `prompt_llm` raising `LLMAuthError(AUTH_MESSAGE)` makes
  `run_planning_prompts` raise `WorkflowAbort` with reason `"auth"`, stage
  `"Prompt 1 (auth)"` and `AUTH_HINT` in the message; and `"auth"` is not a key of
  `CREATE_PLAN.failure_labels` (the runtime maps it to `planning_failed`).
- Unchanged: `test_argument_parsing.py`, `test_branch_management.py`,
  `test_prerequisites.py`, `test_prerequisites_trust.py`.

## Done when

- `core.py` holds only `create_plan` and `run_create_plan_workflow`; both at C901 ≤ 15
  with no `noqa: C901`; no `_handle_workflow_failure`, `update_success_label` or
  `constants.py` left.
- `mcp__mcp-tools-py__run_lint_imports_check` passes, including the new
  `workflow_scripts` contract; all `create_plan` tests pass with the output lines,
  phase lines, labels and comments of today.
