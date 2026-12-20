# Step 1 – `/analyse` reply only confirms the status

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`: shorten the
success reply of the generated `analyse-command.yml` script. Write the tests first, then
the change. Run the project's checks and make one commit.

## WHERE

- `src/mcp_coder/cli/commands/define_labels_actions.py` – `_ANALYSE_SCRIPT`
- `tests/cli/commands/test_define_labels_actions.py` – parametrized `test_script_contains` (around line 441)
- `tests/cli/commands/test_define_labels_analyse_auto.py` – new test in `TestAnalyseAutoCommand`

## WHAT

No new functions. Only the last line of `_ANALYSE_SCRIPT` changes:

```js
// before
await say(`✅ Status set to \`${target}\` (from \`${current}\`): the bot starts the analysis.`);
// after
await say(`✅ Status set to \`${target}\` (from \`${current}\`).`);
```

The refusal replies ("⚠️ Not started: …", "⚠️ Cannot start the analysis. …") stay unchanged.

## Tests (first)

1. In `test_define_labels_actions.py`, change the pinned fragment to
   `"✅ Status set to \\`${target}\\` (from \\`${current}\\`)."`. The file is close to the
   size limit, so edit the lines in place.
2. In `test_define_labels_analyse_auto.py`, add a test like `test_generic_success_comment`
   for `/approve`:
   ```python
   def test_success_reply_confirms_status_only(self) -> None:
       """Success reply names the status; GitHub can't know whether a bot picks it up."""
       assert "the bot starts" not in _script(_bundled_yml())
   ```

## DATA

The generated YAML differs only in that one line. Repositories that already have the file
get the new text when they run `define-labels --generate-github-actions` again.

## Done when

The tests pass and the commit contains only these three files.
