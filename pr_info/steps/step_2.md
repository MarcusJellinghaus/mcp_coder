# Step 2 – `define-labels` says when `/analyse` is not set up

## LLM prompt

Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`: in
`write_github_actions`, print one line when `issue_conversation` is off and
`analyse-command.yml` does not exist. Write the tests first, then the change, then the docs.
Run the project's checks and make one commit.

## WHERE

- `src/mcp_coder/cli/commands/define_labels_actions.py` – `write_github_actions`
- `tests/cli/commands/test_define_labels_analyse_auto.py` – new tests (the file is small; no new test file)
- `docs/getting-started/label-setup.md` – line ~130
- `docs/cli-reference.md` – `--generate-github-actions` bullet (~line 616), edited in place

## WHAT

`write_github_actions(project_dir, labels_config, dry_run=False, issue_conversation=False) -> list[str]`:
the signature and return value stay the same. Add an `else:` to the existing
`if issue_conversation / elif analyse.exists()` chain.

## ALGORITHM

```
if issue_conversation:        add analyse-command.yml to files_to_write     (unchanged)
elif analyse.exists():        log OUTPUT "... left unchanged ..." note        (unchanged)
else:                         log OUTPUT "/analyse is not set up: issue_conversation is not on
                                          for this repository in this machine's config."
if dry_run: ...                                                              (unchanged)
```

The new branch runs before the `dry_run` return, so a dry run prints the line too.
`define_labels.py` calls `write_github_actions` only with `--generate-github-actions` or
`--all`, so the line appears only then. `get_repo_flag` returns False both for "off" and for
"no matching section", and the line is correct in both cases.

The new text must not contain "left unchanged": an existing test
(`test_flag_off_leaves_existing_file`) counts records with that text.

Update the docstring: "With the flag off, an existing analyse-command.yml is left alone
and a note is logged; without the file, a line says that /analyse is not set up."

## Tests (first) – in `test_define_labels_analyse_auto.py`

Use `caplog` at `logging.DEBUG`. Add `import logging`.

1. `@pytest.mark.parametrize("dry_run", [False, True])` – flag off, no file → exactly one
   record contains "/analyse is not set up", and no analyse file is written.
2. Flag off, file present → no record contains "/analyse is not set up". The existing test
   already covers the "left unchanged" note.
3. Flag on → no record contains "/analyse is not set up".

## Docs

- `label-setup.md:130`: after "an existing `analyse-command.yml` is left alone and a note is
  printed", add: "without the file, a line says that `/analyse` is not set up."
- `cli-reference.md:616`: append to the bullet: "; with the flag off and no `analyse-command.yml`, it prints
  that `/analyse` is not set up." (With the flag off and an existing file, the "left
  unchanged" note is printed instead.)
  Change only that line.

## DATA

The return value is unchanged (2 paths with the flag off, 3 with it on).
