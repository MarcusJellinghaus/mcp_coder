# Summary — Log the duration of each workflow phase (#1655)

## Goal

Make the time mcp-coder spends outside LLM sessions visible in a build's
console. Every workflow phase logs one INFO start line and one INFO end line
with its duration; `tools/workflow_timing/build_timeline.py` reads those lines
from the Jenkins console and reports each phase's **self-time** between the
LLM turns.

Builds on #1649: `mcp_coder.llm.run_context.get_workflow()` returns the
workflow name (CLI command, spaces → `-`) or `None`.

## Line format (fixed, no free text)

```
phase=<name> event=start workflow=<w>[ step=<s>]
phase=<name> event=end status=<ok|error|exit> duration_s=<n.n> workflow=<w>[ step=<s>]
```

- `workflow` = `get_workflow()`, `None` → `unknown` (also on hub worker threads,
  which do not see the main thread's context).
- `step` only where the caller passes it (implement task `step_num`, review
  `round_number`, CI fix `fix_attempt + 1`). Nested phases do not inherit it.
- Always INFO, also for `status=error` (Jenkins Text Finder marks builds UNSTABLE
  on ` - WARNING - ` / ` - ERROR - `). Hidden when the log level is OUTPUT.
- No `extra=` (would append JSON), no issue number, no messages.

## Architectural / design changes

1. **New module `mcp_coder.workflow_utils.phase_log`** with one public API:
   `log_phase(name, step=None)` — a `@contextlib.contextmanager` generator.
   Because `contextmanager` objects are `ContextDecorator`s that build a fresh
   generator per call, the same object works as `with log_phase(...) as phase:`
   and as `@log_phase(...)` decorator, thread-safe, without a custom class.
   It yields a `Phase` handle whose `fail()` marks the phase `error`.
   It catches `BaseException` only to choose the status, always re-raises,
   never raises anything of its own. Layering is unchanged:
   `workflow_utils` → `llm.run_context` is already allowed (import-linter + tach).
2. **One wrapping rule (KISS):**
   - **Decorator** when the phase is exactly one helper call (status comes
     from exceptions only: `ok` unless the helper raises).
   - **`with` block** only when the phase spans several calls, has no helper,
     or needs `step=`; only `with` blocks call `phase.fail()`.
   - Each phase is wrapped at **exactly one level**: in the shared helper when
     one exists, never again at its call sites.
3. **Status:** `exit` on `SystemExit` / `KeyboardInterrupt`; `error` on any
   other exception or after `phase.fail()`; else `ok`. Shared-helper phases are
   `ok` unless the helper raises. A retried implement task attempt is `ok`.
   The create-pr and create-plan phases use the decorator form, so a failing
   return value (`False`, `(None, err)`, `None`) still logs `status=ok`;
   implement's `prerequisites` uses `phase.fail()` and logs `error`. The
   README's "Phase lines" section states this.
4. **LLM calls are not wrapped** (transcripts time them); phases that contain
   LLM calls are wrapped as a whole.
5. **Timeline tooling:** a pure parser `phase_spans()` in
   `tools/workflow_timing/_sources.py` next to `server_check_spans`, and pure
   self-time / timeline functions in `build_timeline.py`. Nesting is inferred
   from containment; self-time = phase interval minus the union of the shorter
   phases it contains and the LLM turns overlapping it. No explicit tree.
6. **Small refactors only where the wrap needs them:**
   - `implement/task_processing.py`: the part of `process_single_task` after
     the tracker read moves into `_run_task(...)` so the task phase's status
     is decided in one place.
   - Review round: the loop body is re-indented under `with` (expected to fit
     the 750-line limit; if not, the round body moves into
     `review/round.py` — see step 6).

## Phase catalogue

**Shared (wrapped once, in the helper):**

| Phase | Where | Form |
|---|---|---|
| `formatter_config` | `workflow_steps/commit.py::check_formatter_config` | decorator |
| `formatter` | `workflow_steps/commit.py::run_formatters` | decorator |
| `commit` | `workflow_steps/commit.py::commit_changes` | decorator |
| `push` | `workflow_steps/commit.py::push_changes` | decorator |
| `ci_wait` | `workflow_steps/ci.py::_poll_for_ci_completion` | decorator |
| `ci_fix` | `workflow_steps/ci.py::check_and_fix_ci`, each fix-loop iteration, `step=fix_attempt + 1` | `with` |
| `rebase` | `workflow_steps/rebase.py::_attempt_rebase_and_push` | decorator |
| `mergeable_wait` | `workflow_steps/rebase.py::_poll_mergeable_state` | decorator |
| `code_scanning_wait` | `workflow_steps/merge.py::_wait_for_code_scanning` | decorator |
| `auto_merge` | `workflow_steps/merge.py::run_auto_merge` | decorator |
| `issue_resolution` | `workflow_steps/merge.py::resolve_merge_issue_number` | decorator |
| `pr_description_refresh` | `workflow_steps/pr_description.py::refresh_pr_description` | decorator |
| `label` | `workflow_utils/label_transitions.py::apply_final_label` | decorator |
| `failure_comment` | `workflow_utils/failure_handling.py::handle_workflow_failure`, `post_issue_comment` | decorator |
| `check_gate` | `workflows/implement/check_loop.py::_run_group` | decorator |
| `rebase_llm` | `workflows/rebase_automated.py::rebase_with_llm_fallback`, after the `_mcp_coder_dir_problem` early return | `with` |
| `ci_wait` | `cli/commands/check_branch_status.py::_poll_ci` (async) | `with` |
| `branch_status` | `workflows/review/core.py`, the `collect_branch_status` call | `with` |

**Per workflow:**

| Workflow | Phases |
|---|---|
| implement | `prerequisites` (`with`, core.py), `task_tracker_prep` (`with`, core.py), `task` (`with`, `step=step_num`, task_processing.py), `finalisation` (decorator on `run_finalisation`) |
| review-* | `context` (decorator `_resolve_context`), `open_tasks_gate` (`with` after the flag return), `review_round` (`with`, `step=round_number`), `ci_proven_gate` (decorator), `round_log_flush` (decorator `_flush_round_log`), `after_steps` (`with` after the flag return) |
| create-plan | `prerequisites`, `branch`, `pr_info_setup`, `output_validation` (decorators in `create_plan/prerequisites.py`), `plan_commit`, `plan_push` (`with` in core.py) |
| create-pr | `prerequisites`, `branch_linkage`, `pr_summary`, `cleanup`, `pr_create`, `pr_assignee`, `closing_refs_fallback` (decorators in core.py), `pr_resume_lookup`, `rebase_precheck` (decorators in pre_creation.py) |
| fix-ci | `branch_lookup`, `ci_fix_flow` (`with` in core.py) |
| fix-conflict | `branch_lookup`, `merge_verdict` (`with` in core.py); `issue_resolution` is shared |

Implement's final-check block is covered by the nested `check_gate`,
`formatter`, `commit`, `push` phases and the LLM fix turns; `finalisation`
wraps `run_finalisation`. Review-plan gets no `open_tasks_gate` /
`after_steps` lines (both open after their config-flag return).

## Files

**Created**

- `src/mcp_coder/workflow_utils/phase_log.py`
- `tests/workflow_utils/test_phase_log.py`
- `tests/workflow_steps/test_phase_lines_commit_ci.py`
- `tests/workflow_steps/test_phase_lines_rebase_merge.py`
- `tests/workflow_utils/test_phase_lines_shared.py`
- `tests/workflows/implement/test_phase_lines.py`
- `tests/workflows/review/test_phase_lines.py`
- `tests/workflows/create_plan/test_phase_lines.py`
- `tests/workflows/create_pr/test_phase_lines.py`
- `tests/workflows/fix_ci/test_phase_lines.py`
- `tests/workflows/fix_conflict/test_phase_lines.py`
- `tests/tools/workflow_timing/test_phase_spans.py`
- `tests/tools/workflow_timing/test_build_timeline.py`

**Modified**

- `tests/conftest.py` (fixture `phase_lines`)
- `src/mcp_coder/workflow_steps/commit.py`, `ci.py`, `rebase.py`, `merge.py`, `pr_description.py`
- `src/mcp_coder/workflow_utils/label_transitions.py`, `failure_handling.py`
- `src/mcp_coder/workflows/rebase_automated.py`
- `src/mcp_coder/cli/commands/check_branch_status.py`
- `src/mcp_coder/workflows/implement/check_loop.py`, `core.py`, `task_processing.py`, `finalisation.py`
- `src/mcp_coder/workflows/review/core.py`, `steps.py`, `gates.py`, `handoff.py`
- `src/mcp_coder/workflows/create_plan/core.py`, `prerequisites.py`
- `src/mcp_coder/workflows/create_pr/core.py`, `pre_creation.py`
- `src/mcp_coder/workflows/fix_ci/core.py`
- `src/mcp_coder/workflows/fix_conflict/core.py`
- `tools/workflow_timing/_sources.py`, `build_timeline.py`, `README.md`

`.large-files-allowlist` stays unchanged.

## Steps

1. `log_phase` + `phase_lines` test fixture
2. Shared phases in `workflow_steps/commit.py` and `ci.py`
3. Shared phases in `workflow_steps/rebase.py`, `merge.py`, `pr_description.py`
4. Remaining shared phases: label, failure comment, check gate, LLM rebase, `check branch-status` CI wait
5. implement workflow phases
6. review workflow phases
7. create-plan workflow phases
8. create-pr workflow phases
9. fix-ci and fix-conflict workflow phases
10. `phase_spans` console parser in `tools/workflow_timing/_sources.py`
11. Self-time timeline in `build_timeline.py` + README

## Testing conventions (all steps)

- `caplog` tests use the root fixture `phase_lines` (step 1); it returns the
  parsed phase records as dicts (`phase`, `event`, `status`, `duration_s`,
  `workflow`, `step`).
- "One level only" tests run the **real** helper (externals mocked) and assert
  exactly one start and one end line for its phase. Tests that patch a decorated
  helper replace the wrapper and see no lines — never assert phase lines there.
- The root autouse fixture `reset_workflow_context` clears the workflow; tests
  that need one call `set_workflow(...)` (no new fixture).
- New test files rather than growing existing ones (several are near 750 lines).
