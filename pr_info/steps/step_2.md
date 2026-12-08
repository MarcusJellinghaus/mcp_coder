# Step 2 — Docs show `/epic_run --issues`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only. Edit the three docs exactly as listed under "Edits". Then run the checks under "Checks" and commit once.

## WHERE

- `docs/processes-prompts/claude_cheat_sheet.md`
- `docs/processes-prompts/development-process.md`
- `docs/repository-setup/claude-code.md`

## WHAT

Prose only: no functions, no signatures.

## HOW

- Use `edit_file` with the anchors below.
- An anchor not found verbatim → write one line to `pr_info/.blocked.txt` naming the file and anchor, and stop.
- Inside a Markdown table cell, write `|` as `\|`.

## ALGORITHM

None (text edits).

## DATA

None.

## Edits

**D1 — `docs/processes-prompts/claude_cheat_sheet.md`, the `/epic_run` table row**

- Anchor: ``| `/epic_run <epic>` | Work through an epic's sub-issues in epic order, gated by native blockers:``
- New: ``| `/epic_run <epic> \| --issues <N,N,...>` | Work through an epic's sub-issues in epic order, or a list of issues in list order, gated by native blockers:``

**D2 — `docs/processes-prompts/development-process.md`, the `/epic_run` paragraph**

- Anchor: ``/epic_run <epic>` runs an epic's sub-issues in one session, in epic order``
- New: ``/epic_run <epic>` runs an epic's sub-issues in one session (`/epic_run --issues <N,N,...>`: a list of issues, in list order), in epic order``

**D3 — `docs/repository-setup/claude-code.md`, the `/epic_run` table row**

- Anchor: ``| `/epic_run` | Work through an epic's sub-issues in one session:``
- New: ``| `/epic_run` | Work through an epic's sub-issues, or a list of issues (`--issues <N,N,...>`), in one session:``

## Tests

None (docs only).

## Checks

1. `run_mypy_check`, `run_ruff_check`.
2. Pytest with the unit filter from `CLAUDE.md`. Docs aren't covered by unit tests, so the targeted run is the three files from step 1.
3. `run_format_code`, then commit the three docs with the message `docs(epic_run): show the --issues form`.
