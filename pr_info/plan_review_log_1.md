# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_1.md:111` — low — The `!` and `—` cases use `ATTENTION_MARKER` and `NO_ACTION` directly as the "produced" text, so `glyph in produced` checks nothing for them. Decision 7 asks for what the cell code produces. `—` could come from a `NEXT_ACTION_COLUMN.text` row whose `next_action` is the contributor's output. Otherwise, state that both cases only pin the literal.
`pr_info/steps/step_1.md:122` — low — `test_progress_text_and_order_text` tests `assess/epic.progress_text` and `columns/work_order.order_text` inside `tests/hub/core/test_legend.py`. The planning principle is that test structure mirrors source structure. Move these asserts to `tests/hub/core/assess/test_epic.py` and `tests/hub/core/columns/test_work_order.py`, which are not near the size limit.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 111), make the `!` and `—` legend test cases check glyphs that the cell code actually produces, as Decision 7 requires. For `—`, take the text from a `NEXT_ACTION_COLUMN.text` row whose `next_action` comes from the contributor. For `!`, take it from the code path that emits `ATTENTION_MARKER`. If either case can't be produced through the cell code, say in the step that the case only pins the literal constant.
- In pr_info/steps/step_1.md (around line 122), remove `test_progress_text_and_order_text` from `tests/hub/core/test_legend.py`. Move its `assess/epic.progress_text` asserts to `tests/hub/core/assess/test_epic.py` and its `columns/work_order.order_text` asserts to `tests/hub/core/columns/test_work_order.py`, so the tests mirror the source structure.

**Changes**:

applied
applied
applied
