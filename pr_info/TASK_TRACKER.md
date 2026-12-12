# Task Status Tracker

## Instructions for LLM

This tracks **Feature Implementation** consisting of multiple **Tasks**.

**Summary:** See [summary.md](./steps/summary.md) for implementation overview.

**How to update tasks:**

1. Change [ ] to [x] when implementation step is fully complete (code + checks pass)
2. Change [x] to [ ] if task needs to be reopened
3. Add brief notes in the linked detail files if needed
4. Keep it simple - just GitHub-style checkboxes

**Task format:**

- [x] = Task complete (code + all checks pass)
- [ ] = Task not complete
- Each task links to a detail file in steps/ folder

---

## Tasks

<!-- Tasks populated from pr_info/steps/ by prepare_task_tracker -->

### Step 1: Split `HubEngine` into `EnginePublish` → `EngineCommands` → `HubEngine` — [step_1.md](./steps/step_1.md)

- [x] Implementation: logger string in `test_engine_sources.py`, create `engine_publish.py` and `engine_commands.py`, make `HubEngine` inherit from `EngineCommands`
- [x] Quality checks — fix all issues (issue requires the `hub_ui_integration` tests and no cyclic import for the new modules)
- [x] Commit message prepared

### Step 2: Split `tests/hub/core/test_engine_cycles.py` — [step_2.md](./steps/step_2.md)

- [ ] Implementation: move tests into `test_engine_cycle_runs.py`, `test_engine_cycle_triggers.py` and `cycles/test_base.py`; collected count still adds up to 32
- [ ] Quality checks — fix all issues (issue requires the `hub_ui_integration` tests and file size ≤ 650 lines)
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: compact diff shows only moves, imports and the allowed edits
- [ ] PR summary prepared
