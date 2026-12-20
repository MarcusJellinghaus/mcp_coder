# Summary — #1946: verify warns when a CommandToolkit test step has no JUnit report, and prints toolkit hints

Part of epic #1945 (test tiers).

## Goal

- `mcp-coder verify` warns for each `test` step of the `command` toolkit whose
  parser is not `junit`. Such a step reports a failure as one finding for the
  whole step, not one finding per failing test.
- The toolkit rows of `mcp-coder verify` print `VerifyItem.hint` under the
  item's row, as the other verify sections do.
- The docs describe the warning and how to set up a JUnit report.

## Architectural / design changes

- **Hints shown in toolkit verify rows.** `project_toolkit.py` gets one helper,
  `_item_rows(item, status, symbols, indent) -> list[Row]`. It returns the
  item's row, followed by `hint_row(f"-> {item.hint}")` when the item has a
  hint. `_shared_rows` and `_group_rows` both use it, so the item row is no
  longer built in two places. Hint rows have no marker, so the `[ERR]`-based
  result of `toolkit_rows` is unchanged. Python repos now show mcp-tools-py's
  existing hints too.
- **New warning, emitted only in `CommandToolkit.verify()`.** The check sits in
  `verify()`'s existing loop over `parsed.steps`, which already knows the
  action and depth. `parse_config`, `Problem`, `run()` and the format
  pre-flight are unchanged. The pre-flight calls `verify(..., "format")` only
  and keeps only `error` items, so it never sees the warning.
  - name: `test.<depth>[<index>]`, where `<index>` is the 1-based position among
    the depth's well-formed steps;
  - message: `"<label>: no JUnit report; failures come back as one finding per step"`,
    the same for every depth;
  - hint: a concrete `parser = "junit"` / `report = "reports/junit.xml"`
    example plus a GitHub URL to the npm example in `docs/configuration/toolkits.md`
    (a full URL, like `_CONFIGURE_URL` in `toolkit_runner.py`, because the
    repo being verified is not mcp-coder).
- **Accepted side effects.**
  - With an `exit-code` test step, `verify("test")` returns only warnings. The
    intersection in `_shared_rows` is then empty, so `command [OK]` shows under
    the `format` / `check` groups instead of under the Toolkit row.
  - The index counts only well-formed steps. It can differ from the config
    position only after a malformed step in the same depth, which is already
    an error.
  - No warning without a `test@*` binding: `verify()` runs only for requested
    actions.
- **No new modules, classes or config keys. No opt-out.**

## Files modified

| File | Change |
|------|--------|
| `src/mcp_coder/cli/commands/verify/project_toolkit.py` | `_item_rows` helper; hints printed in `_shared_rows` / `_group_rows`; docstring |
| `tests/cli/commands/verify/test_project_toolkit.py` | hint rendering test; extend `test_command_project_passes` |
| `docs/architecture/toolkit-interface.md` | § Verify: hints are now shown |
| `src/mcp_coder/toolkits/command/toolkit.py` | warning in `verify()`; hint and URL constants |
| `tests/toolkits/command/test_toolkit_describe.py` | adjust `test_clean_config_is_single_ok`; new parametrized warning test |
| `docs/configuration/toolkits.md` | § Errors bullet, § Bindings mention, vitest JUnit bullet in the npm example |

No files are created or deleted.

## Steps

1. Print toolkit `VerifyItem` hints in `mcp-coder verify` (+ architecture doc).
2. Warn about `test` steps without a JUnit report in `CommandToolkit.verify()`
   (+ config docs).
