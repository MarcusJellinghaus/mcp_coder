# Step 5: Levels note in `help.py` and `docs/cli-reference.md`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
Test first, then the change. Run the checks listed in the summary; one commit.

## WHERE

- `src/mcp_coder/cli/commands/help.py` (line ~24)
- `docs/cli-reference.md` (the `--log-level` line, ~line 63)

## WHAT / HOW

- `help.py`: the level list becomes `(DEBUG, INFO, OUTPUT, WARNING, ERROR, CRITICAL)`.
- `docs/cli-reference.md`: after the code block containing the `--log-level`
  line, add one sentence:
  "OUTPUT shows what a user running a command needs: one line per workflow
  stage, the outcomes and unusual cases that ended fine; INFO adds the detail
  for a log file."

## ALGORITHM

None.

## DATA

None.

## Tests

- In the existing help test module (search `tests/` for `get_help_text`), assert
  the help text contains `OUTPUT` in the `--log-level` line.
