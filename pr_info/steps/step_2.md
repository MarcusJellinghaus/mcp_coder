# Step 2 — Hub design doc fixes

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement step 2
> only (documentation, no code), then run the checks listed under "Rules for every
> step" in the summary. Produce exactly one commit.

## WHERE

- `docs/hub/architecture.md`
- `docs/hub/data-model.md`

## WHAT

1. `architecture.md` §3, bullet "Filters hide, highlight greys": replace the last
   sentence "The UI proxy only sorts." by: "The UI has no proxy model: the source
   model sorts (a Python sort per level plus `layoutChanged`), the engine filters."
2. `architecture.md` §8, bullet "Shared fixtures": `tests/hub/conftest.py` holds the
   snapshot builder, fake engine and fake action runner (Qt-free); the window over the
   fake engine lives in `tests/hub/ui/conftest.py` (H1b).
3. `data-model.md` row `next_action`, `why`, `inline_action` (§4.10 table): the
   "Next Action column, tooltip, button" cell becomes "Next Action column, tooltip;
   `RowView.inline_action` unused by H1b (the inline button is the applicable
   `Action.inline` action with the lowest `order`, chosen by `inline_action()` in
   `hub/ui/tree_model.py` and painted by `hub/ui/delegate.py`)".

## HOW / ALGORITHM / DATA

Text edits only; keep the surrounding wording and table format. No tests (docs only);
run `mcp__mcp-workspace__check_file_size` to confirm nothing crosses the limit.
