# Step 5 — Doc fixes

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`:
> update the two doc rows. No code changes. One commit.

## WHERE

- Modify `docs/hub/data-model.md` (§4.2, row `tasks`)
- Modify `docs/hub/data-inventory/issue.md` (row `tasks`)

## WHAT

`docs/hub/data-model.md` §4.2, row `tasks`:

- type `TaskCount(open, total) \| None` → `TaskCount(open, total, open_items) \| None`;
  add "`open_items` = stripped text after the checkbox of each open task, in
  body order".
- source `count_tasks(body)` (planned: T1) → `count_tasks(body)`
  (`hub/core/tasks.py`), stored as the `TASKS` cell.

`docs/hub/data-inventory/issue.md`, row `tasks`:

- type → `TaskCount(open, total, open_items) \| None`.
- existing-code column: now `count_tasks` (`mc:hub/core/tasks.py`), reusing
  `is_task_line` / `CHECKBOX_PATTERN` through the
  `workflow_utils/task_tracker.py` shim, adds `*` / `+` / ordered bullets,
  blockquotes, fence and HTML-comment skipping.
- status `missing: T1` → `exists: T1`.

Keep the table pipes escaped (`\|`) as in the surrounding rows. No other doc
changes (R-110 wording stays).
