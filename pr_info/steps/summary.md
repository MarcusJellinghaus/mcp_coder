# Summary — #1886 Workflow runtime and layered workflow scripts (pilot: `create_plan`)

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Goal

A workflow script reads like the process it runs: the order of the steps and the
business decisions, nothing else. Failure reporting, labels, end lines and the safety
net move one layer down into a shared **workflow runtime**. `create_plan` is the pilot:
its `run_create_plan_workflow` (C901 19) and nested `body()` (C901 18, 275 lines, 12
near-identical "build `WorkflowFailure` → `_handle_workflow_failure` → `return 1`"
blocks) become a 9-line script plus a small entry point.

## Architectural / design changes

### Layers (already in `.importlinter`; each gets a clear job)

| Layer | Where | Contains |
|---|---|---|
| Workflow script | `workflows/create_plan/core.py` | Step order and business decisions only, plus the public entry point |
| Workflow definition | `workflows/create_plan/definition.py` | The workflow's data: title, busy label, failure-reason → label table, success-label rule, step texts, comment parts, end line |
| Workflow-specific steps | `workflows/create_plan/steps.py` | Step wrappers: take the run context, call a technical helper, return a result or raise `WorkflowAbort` |
| Technical helpers | `prerequisites.py`, `prompts.py`, `workflow_steps`, `workflow_utils` | Unchanged where possible; never receive the run context |
| Shared steps | `workflow_steps/commit.py` | `require_formatter_config` (rule of two: `create_plan`, `implement`, `fix_ci`) |
| Workflow runtime | `workflow_utils/runtime.py` (new) | `RunContext`, `WorkflowDefinition`, `log_step`, `run_workflow` |
| Abort type | `workflow_utils/failure_handling.py` | `WorkflowAbort` (+ `from_llm_error`), the `WorkflowAbort` branch in `run_guarded` |

### Key design elements

- **`WorkflowAbort(BaseException)`** — `reason`, `stage`, `message`, `next_step=None`.
  A `BaseException` so the ~296 `except Exception` lines in `src/` never swallow it
  (decision 1). A plain subclass, never a frozen dataclass (`contextlib` sets
  `__traceback__`). `WorkflowAbort.from_llm_error(exc, stage, message=None)` classifies
  an LLM exception via `llm_failure_reason` and fills `{reason}` in the stage template.
- **`run_guarded(..., on_abort=None)`** — one new `except WorkflowAbort` clause:
  with a hook it calls the hook (wrapped like `_safe_net`) and returns 1; without a
  hook it takes today's crash path. Workflows that never raise it see no change.
- **Run context** — one frozen `RunContext` (project dir, issue number, provider,
  MCP config, settings file, issue flags, start time, definition). Passed to every
  step wrapper; no closures.
- **Definition as data** — one frozen `WorkflowDefinition` per workflow. Field names
  follow `ReviewConfig` (`display_name`, `busy_label_id`, `failure_labels`,
  `success_label_id`). The runtime reads it; the script repeats none of it.
- **`log_step(definition, key, /, **values)`** — logs a step text at OUTPUT. Takes the
  definition, not the run, so technical helpers (the prompt chain) can log steps 4–6.
  Positional-only so a `{number}`/`{key}` field cannot clash with a parameter.
- **`run_workflow(run, script)`** — runs the script inside `run_guarded`.
  - Script returns → success: success label (if a rule is set and
    `update_issue_labels`; a failed label returns its rc and logs no end line), end
    line, return 0.
  - `WorkflowAbort` → builds the "Failed" comment, maps the reason to the label
    (unknown → `general`), calls `failure_handling.handle_workflow_failure`, returns 1.
  - Any other escape → today's `run_guarded` crash net ("Crashed", general label,
    `SystemExit` re-raised).
- **Step contract** — a step returns its result or raises `WorkflowAbort`; it never
  returns an exit code and never touches labels or comments. It raises only after the
  `log_phase` of the helper it wraps has ended.
- **Script contract** — a new import-linter `forbidden` contract (direct imports only)
  stops `workflows.create_plan.core` from importing git, GitHub, LLM or subprocess
  modules.
- **Prompt chain raises** — `run_planning_prompts` returns `None` or raises
  `WorkflowAbort` (decision 6).

### `create_plan` after the change

```python
def create_plan(run: RunContext) -> None:
    require_clean_tree(run)
    issue = require_issue(run)
    checkout_issue_branch(run, issue)
    # After the checkout: the plan branch may start from a base with a different
    # formatter config. Before pr_info/: a failure here leaves no pr_info/ behind.
    require_formatter_config(run)
    create_pr_info(run)
    plan_with_llm(run, issue)
    require_plan_files(run)
    commit_and_push(run, f"add plan for issue #{run.issue_number}")
```

### Deliberately not in this PR (KISS; each named in `docs/architecture/workflows.md`)

- The **int return rule** (an `int` from a script is the exit code): written into the
  docs only; #1888/#1889 implement it (decision 10).
- `WorkflowAbort.fields`, a "Next step" comment field, `crash_label_id`, `auto_merge`
  (#1887–#1889).
- Converting `implement`, `review`, `fix_ci`, `fix_conflict`, `create_pr`, rebase.

### Accepted deviations (list them in the PR description)

- Console line "Planning prompts execution failed" is dropped (decision 7; the failure
  banner already reports it, `docs/architecture/logging.md` rule 4).
- Step lines, the end line and moved `logger.error` lines come from the runtime /
  steps loggers instead of `create_plan.core` / `prompts` (visible only in the INFO
  console format and the JSON log). Phase lines still come from `phase_log`.
- Crash tracebacks have extra frames.
- The `manage_branch` issue number comes from the fetched issue (`issue["number"]`),
  the same value as before.

## Files

### Created

| File | Purpose |
|---|---|
| `src/mcp_coder/workflow_utils/runtime.py` | `RunContext`, `WorkflowDefinition`, `log_step`, `run_workflow` |
| `src/mcp_coder/workflows/create_plan/definition.py` | `CREATE_PLAN` definition |
| `src/mcp_coder/workflows/create_plan/steps.py` | `create_plan` step wrappers |
| `tests/workflow_utils/test_workflow_abort.py` | `WorkflowAbort`, `from_llm_error`, `run_guarded` abort branch |
| `tests/workflow_utils/test_runtime.py` | Runtime tests |
| `tests/workflow_steps/test_commit_formatter_step.py` | Shared formatter step |
| `tests/workflows/create_plan/conftest.py` | Autouse stubs keeping failure comments away from real git |
| `tests/workflows/create_plan/test_definition.py` | `success_label`, `failed_parts`, `end_line`, step texts |
| `tests/workflows/create_plan/test_steps.py` | Step wrappers: results and `WorkflowAbort` per failure |
| `docs/architecture/workflows.md` | Layers, contracts, how to write a workflow |

### Modified

| File | Change |
|---|---|
| `src/mcp_coder/workflow_utils/failure_handling.py` | `WorkflowAbort`; `on_abort` in `run_guarded` |
| `src/mcp_coder/workflow_steps/commit.py` | `require_formatter_config` shared step |
| `src/mcp_coder/workflows/create_plan/core.py` | Script + entry point only |
| `src/mcp_coder/workflows/create_plan/prompts.py` | Raises `WorkflowAbort`; step lines via `log_step` |
| `src/mcp_coder/workflows/create_plan/prerequisites.py` | `update_success_label` removed |
| `src/mcp_coder/workflows/create_plan/__init__.py` | `_handle_workflow_failure` export removed |
| `.importlinter` | `workflow_scripts` contract |
| `tests/workflows/create_plan/test_failure_handling.py`, `test_formatting.py`, `test_guard_net.py`, `test_main.py`, `test_output_lines.py`, `test_phase_lines.py`, `test_plan_prompt_slots.py`, `test_prompt_failure_auth.py`, `test_prompts.py`, `test_success_label_gate.py` | Patch targets / raising prompt chain |
| `docs/architecture/architecture.md`, `docs/README.md` | Link `workflows.md` |
| `docs/hub/data-inventory/issue.md`, `docs/hub/data-inventory/repo.md` | Updated source references |

### Deleted

| File | Reason |
|---|---|
| `src/mcp_coder/workflows/create_plan/constants.py` | `FAILURE_LABELS` and `PLAN_CREATION_LABEL` move into the definition (`steps.py` imports the label) |

Unchanged: `cli/commands/create_plan.py`, `tach.toml`, `test_argument_parsing.py`,
`test_branch_management.py`, `test_prerequisites.py`, `test_prerequisites_trust.py`.

## Steps

1. `WorkflowAbort` and the `run_guarded` abort branch (`workflow_utils/failure_handling.py`).
2. The workflow runtime (`workflow_utils/runtime.py`).
3. The shared formatter-config step (`workflow_steps/commit.py`).
4. Convert `create_plan` to a layered workflow script, plus the script import contract.
5. Documentation (`docs/architecture/workflows.md` and references).

## Rules for every step

- Behaviour stays identical except the deviations above: exit codes, labels, label
  transitions, failure-comment text, stage and message texts, step lines (must keep
  matching `SECTION_PATTERN` in `tests/section_pattern.py`), phase names
  (`plan_commit`, `plan_push`, …) and MLflow step names (`plan_analysis`,
  `plan_simplify`, `plan_create`).
- Before changing any console text, check `tools/jenkins_issue_patterns.toml`.
- Every touched function at C901 ≤ 15, no new `noqa: C901`; every file under 750 lines.
- Functions that raise `WorkflowAbort` document it in a `Raises:` section (DOC501).
- Never write `pytest.raises(Exception)` or `except Exception` for a `WorkflowAbort`;
  use `pytest.raises(WorkflowAbort)`.
- Code comments and docstrings say what the code does and why — not which issue changed it.
