# Step 4 — Slim `docs/cli-reference.md` (docs only)

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only. Docs only, no code. One commit.

## Why
`docs/cli-reference.md` is at 749 lines; step 6 adds about 8 lines for `config get`, and the issue requires the file to stay ≤ 650 lines. This step brings it to **≤ 638 lines**. Content moves; it is not rewritten.

## WHERE
- `docs/cli-reference.md`
- New `docs/cli-details.md`
- `docs/configuration/setup.md`
- `docs/README.md`

## WHAT
1. **Delete duplicated subsections** under "Common Options": `### MCP Configuration`, `### Claude Code Settings`, `### First Time Setup` (their content is in `configuration/config.md` `[mcp]` / `[claude]` and `repository-setup/README.md`).
   - In the `--mcp-config` / `--settings` bullet replace "See below." with links: `[mcp]`(configuration/config.md#mcp) and `[claude]`(configuration/config.md#claude).
   - Keep one line after the Common Options bullets: `First-time setup: [Repository Setup](repository-setup/README.md).`
   - Before deleting, check that every fact in them is in the target page; add any missing sentence there.
2. **`### setup`**: keep the purpose paragraph and the usage code block; move the flag list, the exit-code paragraphs and the launcher note into a new `## Flags and exit codes` section of `docs/configuration/setup.md`. Leave a closing line `Flags, exit codes and schema: [Project setup](configuration/setup.md).` In `setup.md`, change line 10 ("Flags and exit codes: [CLI reference](../cli-reference.md#setup-1).") to point to its own `#flags-and-exit-codes` section.
3. **New `docs/cli-details.md`** ("# CLI command details", one intro line: details that don't fit the [CLI Reference](cli-reference.md)). Move into it, each as a `## <command>` section, everything after the usage block of:
   - `### init` (toolkit, `.gitignore`, rules-file details, examples),
   - `### check branch-status` (option bullets, failure conditions, behaviour notes, notes, examples),
   - `### check file-size` (option bullets, note, examples).
   In `cli-reference.md` each of these keeps: heading, the first purpose sentence, the usage code block, and `Details: [CLI command details](cli-details.md#<anchor>).` Fix relative links inside moved text (both files are in `docs/`, so most stay valid; links into `#rebase` etc. become `cli-reference.md#rebase`).
4. `docs/README.md`: add `cli-details.md` next to the CLI Reference entries.

## Constraints
- Keep every `##`/`###` command heading and the "Command List" tables unchanged (`tests/docs/test_cli_reference.py` and inbound anchors such as `cli-reference.md#check-file-size`, `#setup-1`, `#gh-tool-merge-pr` rely on them).
- Search `docs/` for `cli-reference.md#mcp-configuration`, `#claude-code-settings`, `#first-time-setup` and fix any hit.
- If the file is still above 638 lines after items 1–3, also move the option bullets of `### verify` to `docs/cli-details.md` the same way.

## Tests
No new tests. `tests/docs/test_cli_reference.py` must still pass; `docs/cli-reference.md` ≤ 638 lines.
