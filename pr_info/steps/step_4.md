# Step 4 — Docs and this repo's `.large-files-allowlist`

Read `pr_info/steps/summary.md` first. Steps 1–3 are done.

## LLM prompt

> Implement step 4 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_4.md`.
> No production code changes. Run pytest (fast unit tests, `-n auto`; includes
> `tests/docs/test_cli_reference.py`) and `check_file_size(max_lines=750, show_allowlisted=True)`.
> Format, then make exactly one commit.

## WHERE

- `docs/cli-reference.md`
- `docs/repository-setup/quality-and-security-checks.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`
- `docs/processes-prompts/refactoring-guide.md`
- `docs/repository-setup/repo.md`
- `.large-files-allowlist`

## WHAT

`docs/cli-reference.md`, `### check file-size` — replace the option paragraph and examples. Do
not name the removed flag (`test_flags_in_command_sections_exist`). Content:
- `--max-lines` (default 600; CI uses 750). `--allowlist-file` (default `.large-files-allowlist`):
  one path per line relative to the project directory, forward slashes, `#` starts a comment,
  also inline.
- Exit codes: 0 pass, 1 violations; 2 for an unreadable allowlist.
- `--update-allowlist` (requires `--max-lines`; the allowlist must be inside the project): keeps
  the leading comment block, writes entries sorted, adds new violations, drops entries for files
  under the limit, missing files, directories, paths outside the project and non-canonical
  spellings (`./x`, wrong case); keeps gitignored or unreadable files. Comments between entries and
  inline comments are not preserved. Prints the changes, or that the file is up to date. Creates
  the file only when there is something to allowlist. A path containing `#` cannot be allowlisted
  (warning).
- `--show-allowlisted`: every entry with its line count, removable ones marked; always exits 0;
  pass `--max-lines 750` to match CI.
- Note: the "Stale allowlist entries" report and `--show-allowlisted` come from the shared
  implementation with the `check_file_size` MCP tool; for gitignored or unreadable files,
  non-canonical spellings and directories they can differ from what `--update-allowlist` keeps.
- Examples:
  ```bash
  mcp-coder check file-size --max-lines 400
  mcp-coder check file-size --update-allowlist --max-lines 750
  mcp-coder check file-size --show-allowlisted --max-lines 750
  ```

`docs/repository-setup/quality-and-security-checks.md` `## File size`: replace "Locally
`check_file_size` is equivalent: ..." with: the CLI and the `check_file_size` MCP tool are the same
implementation (mcp-workspace); both apply `.large-files-allowlist`, and `.mcp.json` sets
`--file-size-limit 750`. Update the allowlist with
`mcp-coder check file-size --update-allowlist --max-lines 750`.

`docs/repository-setup/claude-permissions/tool-inventory.md` row
`mcp-coder check file-size:*`: reach `read` → `write (--update-allowlist)`; MCP replacement
`check_file_size (cannot update the allowlist)`; mark `✓` → `✓ partly`.

`docs/processes-prompts/refactoring-guide.md` (line ~123 and the checklist item
"`.large-files-allowlist` updated"): instead of removing entries by hand, run
`mcp-coder check file-size --update-allowlist --max-lines 750`.

`docs/repository-setup/repo.md` `## File Size Management`: add
`mcp-coder check file-size --update-allowlist --max-lines 750` to the code block with a one-line
note that it rewrites the allowlist.

`.large-files-allowlist` — edit by hand (no shell); result:

```
# Large files allowlist - files exceeding 750 lines
# These files are grandfathered in; reduce over time per #353
# update with: mcp-coder check file-size --update-allowlist --max-lines 750


docs/configuration/config.md
docs/processes-prompts/github_Issue_Workflow_Matrix.html
tools/safe_delete_folder.py
```

Drop `docs/cli-reference.md` only if it is ≤ 750 lines after the edit above (it was 709); keep it
otherwise, in sorted position.

## Verification

- `check_file_size(max_lines=750, show_allowlisted=True)`: no entry marked removable.
- `check_file_size(max_lines=750)`: passes.
- If either fails because a non-allowlisted file exceeds 750 lines that this issue did not touch,
  write one line to `pr_info/.blocked.txt` and stop.
