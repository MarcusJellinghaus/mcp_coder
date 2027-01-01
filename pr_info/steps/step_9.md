# Step 9: stale docs and comments

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_9.md`. Implement step 9
> only. Run the project's checks until they pass.

## WHERE

- `docs/coordinator-vscodeclaude.md` (cache-file table)
- `docs/configuration/config.md` (`[coordinator]` section)
- `src/mcp_coder/workflows/coordinator/cycle.py`
- `src/mcp_coder/cli/commands/coordinator/commands.py`

## WHAT

- `<repo>.prs.json` is used by the coordinator and the hub (not "coordinator only").
- `<repo>.branches.json`: add the hub to "Used by".
- `config.md`: a non-integer `cache_refresh_minutes` ends the coordinator run with
  exit 1, next to the same statement for `dispatch_delay_seconds`; a value ≤ 0
  logs a warning and the default is used.
- Remove the "Step N" numbering from the comments in `cycle.py` and
  `commands.py`; keep what they explain.

## HOW

Text and comments only.

## ALGORITHM

None.

## DATA

None.

## TESTS

- None to write; existing docs tests must pass.
- Slow / integration: none.
