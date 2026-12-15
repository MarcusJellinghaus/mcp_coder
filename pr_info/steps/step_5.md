# Step 5 — Documentation: `docs/architecture/workflows.md` and references

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`. Steps 1–4
> are done: describe the code as it now is (read `workflow_utils/runtime.py`,
> `workflow_utils/failure_handling.py`, `workflows/create_plan/`). Documentation only;
> no code changes. Follow the repo's writing style (short, no filler). One commit.

## WHERE

- `docs/architecture/workflows.md` (new)
- `docs/architecture/architecture.md` (modify: §5 Building Block View)
- `docs/README.md` (modify: "Architecture & Design" list)
- `docs/hub/data-inventory/issue.md` (modify: `base_branch` row)
- `docs/hub/data-inventory/repo.md` (modify: `auto_review_plan` row)

## WHAT — `docs/architecture/workflows.md` sections

1. **Purpose** — a workflow script reads like the process it runs; everything
   technical lives one layer down.
2. **Layers** — the table from `summary.md` (script, definition, workflow-specific
   steps, technical helpers, shared steps, runtime, platform) with module paths.
3. **Two step tiers** — technical helpers (never receive the run context, may raise
   `WorkflowAbort`, e.g. the prompt chain) vs. step wrappers (`steps.py`: take the run
   context, call a helper, return a result or raise).
4. **Contracts**
   - Step: returns its result or raises `WorkflowAbort(reason, stage, message,
     next_step=None)`; never returns an exit code; never touches labels or comments;
     raises only after the helper's `log_phase` has ended.
   - Script: every business decision is a visible line or `if`; no git, GitHub, LLM or
     subprocess imports (the `workflow_scripts` contract in `.importlinter`; direct
     imports only; add each converted script there).
   - Definition: title, busy label, failure-reason → label table (unknown reasons →
     `general`), success-label rule (may be empty: then the script sets the final
     label), step texts, `failed_parts` / `crashed_parts`, `end_line`.
   - Run context: one frozen object, passed to every step wrapper; no closures.
   - Step lines: the step that opens a section logs its line via `log_step`; the
     script logs nothing; user text is a format value, never part of the template.
   - Runtime: step line format, success label, end line, "Failed" comment and label
     on `WorkflowAbort`, the `run_guarded` crash net on any other escape.
5. **Script return value** — any non-`int` return is success. The **int rule** (an
   `int` is the exit code; no label, no end line) is the agreed design, implemented
   by the first workflow that needs it (#1888 / #1889). Pitfall: a script must not
   return a count as a bare `int`.
6. **`WorkflowAbort` rules** — derives from `BaseException` (why); plain subclass, not
   a frozen dataclass; never raised in async / langchain code or worker threads; never
   escapes `run_workflow`; `pytest.raises(Exception)` does not catch it; steps called
   outside `run_workflow` (entry-point steps, rebase engine, `check_branch_status`,
   unconverted workflows) never raise it and return outcomes instead;
   `run_guarded(on_abort=…)` reports it, without a hook it is a crash.
7. **Rule of two** — a step moves to `workflow_steps` only when two workflows need
   identical behaviour (stage text and reason may be parameters). Example:
   `workflow_steps.commit.require_formatter_config`. Look-alikes that stay separate:
   the clean-tree check, commit and push, the "Uncommitted Changes" section.
8. **How to write a workflow** — short checklist: definition → step wrappers →
   script → entry point (builds `RunContext`, calls `run_workflow`) → add the script to
   the `workflow_scripts` contract → tests (steps patched at `steps.py`, runtime
   behaviour already covered in `tests/workflow_utils/test_runtime.py`).
9. **Known gaps for the other workflows** — copy the issue's list: `review` (Stage =
   lane + round, banner vs. comment Error for `MC-REVIEW-GENERAL-UNLOGGED`, Verdict),
   `fix_conflict` (Verdict / Reason / Base / files / LLM rebase), `create_pr` (PR field,
   cleanup note, caller-chosen category), `implement` (Work saved, Category, Progress,
   extra "Crashed" parts), no Elapsed line on `fix_ci` / `fix_conflict` deliberate
   failures, final label set in the script (`fix_ci`, `fix_conflict`, `review`),
   different end lines (`implement`, `fix_conflict`).
10. **Later extensions** (backward-compatible; each added by the named issue):
    `WorkflowAbort.fields` merged with the definition's fields by label (abort wins,
    `None` removes) (#1887); `crash_label_id` defaulting to `failure_labels["general"]`
    (#1889); `auto_merge` in the run context, `dataclasses.replace` for `create_pr`'s
    two runtime calls (#1889); terminal outcome steps (#1888) and notice steps (#1889)
    — the only steps allowed to touch labels or comments; entry-point steps never raise
    `WorkflowAbort`; #1890 needs nothing from the runtime.

## HOW

- `architecture.md` §5: in the `workflows` row (or right below the table) add one
  sentence linking `[workflows.md](workflows.md)` for the layering inside a workflow.
- `docs/README.md`: add under "Architecture & Design", after the Architecture Overview
  line: `- **[Workflows](architecture/workflows.md)** - Workflow scripts, steps and the
  workflow runtime`.
- `issue.md` `base_branch` row: replace `mc:workflows/create_plan/core.py:517` with
  `mc:workflows/create_plan/steps.py:<line>` (the line reading `issue.get("base_branch")`).
- `repo.md` `auto_review_plan` row: replace `mc:workflows/create_plan/prerequisites.py:307`
  with `mc:workflows/create_plan/definition.py:<line>` (the `get_repo_flag` call).
  Use the real line numbers from the current files.

## Done when

- `docs/architecture/workflows.md` exists and is linked from `architecture.md` and
  `docs/README.md`; both data-inventory references point at existing lines.
