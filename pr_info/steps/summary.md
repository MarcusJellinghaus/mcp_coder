# Summary — Workflow commits name their process stage (#1506)

## Goal

Every workflow commit header starts with a stage label, so a branch's commit
list shows which process stage made each commit:

| Stage | Header |
|---|---|
| create-plan | `Plan creation: add plan for issue #<n>` |
| review-plan, fix | `Plan review[ <run>] round <r>: <LLM header>` |
| review-plan, log | `Plan review[ <run>] round <r>: add review log` |
| implement, tracker | `Implement: add steps to task tracker` |
| implement, step | `Implement step <n>/<total>: <LLM header>` (or `Implement: …` when no step is found) |
| review-implementation, fix | `Code review[ <run>] round <r>: <LLM header>` |
| review-implementation, log | `Code review[ <run>] round <r>: add review log` |
| create-pr | `PR creation: remove pr_info/` |

`<run>` is the review run number (`{n}` of `*_review_log_{n}.md`), shown only
when it is above 1. The LLM keeps writing its own message; the workflow adds
the label. Prompts and the header length limit are unchanged.

## Architectural / design changes

1. **`commit_changes(label=...)`** (`workflow_steps/commit.py`): new optional
   keyword-only argument. When given, the first line of whichever message is
   committed (prepared `pr_info/.commit_message.txt`, LLM generation, or
   `FALLBACK_COMMIT_MESSAGE`) gets `"<label>: "` in front of it. Before
   prefixing, a copied stage label (`Implement`, `Implement step <n>[/<t>]`,
   `Plan|Code review[ <run>] round <r>`, case-insensitive, followed by `: `) is
   stripped. The lane names are hardcoded in that regex because
   `workflow_steps` sits below `workflows` in the import-linter layers and
   cannot read `ReviewConfig`. Callers without a label are unaffected.

2. **Bookkeeping commits** (create-plan, tracker, create-pr): the hardcoded
   messages change in place. No new constants.

3. **Review lane label** (`workflows/review/config.py`): new required field
   `ReviewConfig.stage_label` (`"Plan review"` / `"Code review"`) and the single
   label builder `ReviewConfig.round_label(run_number, round_number)`.
   `display_name` is unchanged (it still titles issue comments).

4. **Round-log message** (`workflows/review/handoff.py`): new one-line helper
   `round_log_message(config, run_number, round_number)` →
   `"<round_label>: add review log"`, used by `core.py` and `_route_to_human`.
   `_flush_round_log`'s `message` becomes required (no unlabelled default).
   `_route_to_human` gets a new required `run_number` argument.

5. **Review loop** (`workflows/review/core.py`): `pending_log` becomes
   `tuple[Path, str] | None` — the log path plus the message built in the round
   that wrote it, so a log landed at the top of the next round keeps the
   previous round's label. The top-of-loop flush stays above `sha_before`.
   The fix commit passes `label=config.round_label(run_number, round_number)`.

6. **Implement step number** (`workflow_utils/task_tracker.py`):
   `STEP_HEADER_PATTERN` moves here from `task_tracker_classify.py` (with a
   capture group for N; the classifier imports it — the other direction would
   be circular). New content helper `_current_step(content)` returns
   `(n, total)` — N of the first `### Step N:` section in `## Tasks` with any
   unchecked box (meta tasks included), `total` the number of step headers —
   or `None`. New public `get_incomplete_tasks_and_step(folder_path,
   exclude_meta_tasks)` returns both from one tracker read.

7. **`process_single_task`** (`workflows/implement/task_processing.py`) calls
   `get_incomplete_tasks_and_step` inside the existing error handling instead
   of `get_incomplete_tasks`, and drops the `Step (\d+)` regex on the task
   name (it always fell back to 1). The same N feeds the commit label,
   `store_session` and `check_and_fix`; with no step found, the label is
   `Implement` and the step number keeps today's fallback of 1 (never 0).

## Files created or modified

### Source (modified)
- `src/mcp_coder/workflow_steps/commit.py`
- `src/mcp_coder/workflows/create_plan/core.py`
- `src/mcp_coder/workflows/implement/task_tracker_prep.py`
- `src/mcp_coder/workflows/create_pr/core.py`
- `src/mcp_coder/workflows/review/config.py`
- `src/mcp_coder/workflows/review/handoff.py`
- `src/mcp_coder/workflows/review/core.py`
- `src/mcp_coder/workflow_utils/task_tracker.py`
- `src/mcp_coder/workflow_utils/task_tracker_classify.py`
- `src/mcp_coder/workflows/implement/task_processing.py`

### Tests (created)
- `tests/workflow_steps/test_commit_label.py`
- `tests/workflows/review/test_core_commit_labels.py`
- `tests/workflow_utils/test_task_tracker_step.py`

### Tests (modified)
- `tests/workflows/create_plan/test_main.py`
- `tests/workflows/implement/test_task_tracker_prep.py`
- `tests/workflows/create_pr/test_workflow_helpers.py`
- `tests/workflows/review/test_config.py`
- `tests/workflows/review/test_handoff.py`
- `tests/workflows/review/test_handoff_route.py`
- `tests/workflows/review/test_after_steps_llm_rebase.py`
- `tests/workflows/review/test_core.py`
- `tests/workflows/implement/test_task_processing.py`
- `tests/workflows/implement/test_task_processing_blocked.py`
- `tests/workflows/implement/test_task_processing_branch_name.py`
- `tests/workflows/implement/test_task_processing_checks.py`
- `tests/workflows/implement/test_task_processing_retry.py`
- `tests/workflows/implement/test_task_processing_bash_grants.py`
- `tests/workflows/implement/test_task_progress_gate.py`

## Steps

1. `commit_changes` label + copied-label stripping
2. Bookkeeping commit messages (create-plan, tracker, create-pr)
3. `ReviewConfig.stage_label` + `round_label` builder
4. Review loop and handoff use the round label
5. Tracker step helper and single-read function
6. `process_single_task` uses the step for label, session and check loop

## Out of scope

Interactive commits, `FORMAT_BEFORE_GATE_MESSAGE`, CI-fix / check-fix /
final-check / finalise / fix-conflict / rescue / rebase commits, merging fix
and log commits, the header length limit and the commit-message prompts.
Whole-tree flushes on terminal review paths keep committing everything
uncommitted under the log label.
