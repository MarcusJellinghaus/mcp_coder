# Step 3 — Next Action inputs: Launch interactive, queued, status step, would-delete

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_3.md`) of issue #1661. It adds the data that the Next Action texts (step 4) and the Assign confirm (step 5) read. No text changes yet. Write the tests first, then the code. Run format, mypy, ruff, `run_lint_imports_check`, and pytest with the unit filter on the test files below. Make one commit.

## WHERE
- `src/mcp_coder/hub/core/assess/interactive_session.py`
- `src/mcp_coder/hub/core/labels.py`
- `src/mcp_coder/workflows/vscodeclaude/assessment.py` — `would_delete`
- Tests: `tests/hub/core/assess/test_interactive_session.py`, `tests/hub/core/test_labels.py`, `tests/workflows/vscodeclaude/test_assessment_layers.py`

## WHAT

`SessionCell` gets two new fields with defaults:
```python
launch_interactive: bool = False
"""D-28: Launch interactive runs for the row's repo (``cycle_repos("interactive", …)``)."""
queued: bool = False
"""A launchable row whose why-line is a ``queued: …`` text (not ``launches next cycle``)."""
```

`InteractiveSessionContributor.contribute`: move the `enabled = cycle_repos(...)` call before `draft.set_cell`, then compute:
```python
launch_interactive = facts.repo.name in enabled
launch_why = (
    _launch_why(capacity, _launch_candidates(ctx, enabled))
    if launch_interactive and open_mode == "launch" else None
)
queued = launch_why is not None and launch_why != LAUNCHES_NEXT_CYCLE
```
Pass both into `SessionCell`. Afterwards, append `launch_why` to `draft.why` when it is set, then the skipped outcomes as today. The why-lines and their order stay the same.

`labels.py`:
- `StatusInfo` gets `step: str | None = None`, with the comment: first `vscodeclaude.commands` entry; for bot statuses, the `STEP_OF_LABEL` workflow.
- `_status_info`:
```python
commands = (entry.get("vscodeclaude") or {}).get("commands") or []
step = str(commands[0]) if commands else STEP_OF_LABEL.get(name)
```
- `session_eligible` stays `bool(commands)`.
- Import `STEP_OF_LABEL` from `mcp_coder.config.workflow_mapping`. The module stays a leaf: no import from `hub.core`.

`assessment.py` (vscodeclaude):
```python
def would_delete(assessment: SessionAssessment) -> bool:
    """Whether the launch cycle deletes this closed session once its guard passes.

    Reuses ``_decide_unguarded``; unknown facts and ``NO_WINDOW`` never delete.
    """
```
Algorithm: `issue_state.unknown` → False; `verdict.rule == NO_WINDOW` → False; else `_decide_unguarded(verdict, issue_state, transition, git_status, signals.directory_empty).action == DELETE`. The Next Action texts (step 4) read it for the "no longer needed" rows.

## DATA
- `status-01:created` → `step == "/issue_analyse"`
- `status-03:planning` → `step == "create-plan"`
- `status-06:implementing` → `step == "implement"`
- `status-10:pr-created` → `step is None`

## Tests
- `test_labels.py`: the steps above, from `load_label_catalogue()`, and a `catalogue_from_config` entry with neither commands nor a mapping → `None`.
- `test_interactive_session.py`:
  - `launch_interactive` is True when the repo is enabled (settings `launch.interactive` plus the repo toggles on), and False under `options.no_launch` or with the repo toggle off.
  - `queued` is True with `LAUNCH_CAPACITY` at `current == max_sessions` and a `create` status row, and False when slots are free.
  - The existing why-line tests still pass unchanged.
- `test_assessment_layers.py`: `would_delete` is True for an ineligible Clean closed session, and False for `NO_WINDOW`, unknown facts, Dirty, or an eligible session.
