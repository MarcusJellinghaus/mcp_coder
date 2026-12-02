# Step 4 — Docs: `merge-pr` next to auto-merge

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md` only. Precondition:
> `mcp-coder gh-tool merge-pr` exists (`src/mcp_coder/cli/commands/merge_pr.py`) and
> `.claude/skills/epic_run/SKILL.md` runs it (step 3); if not, write one line to
> `pr_info/.blocked.txt` and stop. Docs only — no code. Make minimal, in-place edits that keep
> each file's style; link `merge-pr` to `../cli-reference.md#gh-tool-merge-pr` (relative path per
> file). Run the fast unit pytest set (`-n auto`, includes `tests/docs/`), pylint and mypy; all
> must pass. One commit.

## WHERE / WHAT

Phrase used throughout: *"`/epic_run` merges through `mcp-coder gh-tool merge-pr`"* — a guarded
squash-merge that refuses on any showstopper and writes no labels; `/epic_run` then sets
`status-99:merged`.

| File | Change |
|---|---|
| `docs/repository-setup/claude-code.md` (line ~84, `/epic_run` row) | "you review and merge" → "merges each PR through `gh-tool merge-pr`; you review" |
| `docs/processes-prompts/claude_cheat_sheet.md` | `/epic_run` row (~41): "stops for reviews, merges and failures" → "merges through `gh-tool merge-pr`; stops for reviews, refused merges and failures". `status-99:merged` sentence (~171): set by `auto_merge` or by `/epic_run` after `merge-pr` |
| `docs/processes-prompts/development-process.md` | `/epic_run` sentence (~90): same change as the cheat sheet. PR merge row (~104): "GitHub UI; automated with `auto_merge` (→ `status-99`) or by `/epic_run` through `gh-tool merge-pr`" |
| `docs/getting-started/label-setup.md` (status-99 row ~283) | "PR squash-merged by `auto_merge`, or by `/epic_run` after `gh-tool merge-pr` (display-only)" |
| `docs/processes-prompts/processes/10-pr-merge.md` (Tier line ~15) | add: `/epic_run` merges through `merge-pr` (same real-green, alert and SHA guards; also refuses on threads, changes requested, draft and any mergeable state but clean) and sets `status-99`; "a PR blocked by alerts needs a manual merge" gains "or a `merge-pr` run after triage" |
| `docs/processes-prompts/processes/71-pr-follow-up.md` (~36) | the "after triage the PR needs a manual merge" part also names `/epic_run`'s `merge-pr` |
| `docs/processes-prompts/processes/08-pr-creation.md` | one sentence below the auto-merge table: without `auto_merge`, `/epic_run` can merge the `status-10` PR through `gh-tool merge-pr` |
| `docs/configuration/config.md` (Auto-merge section, ~675–701) | one paragraph: `gh-tool merge-pr` runs the same guards independent of `auto_merge` (no rebase, no labels; refuses instead); the "needs a manual merge after triage" bullet adds "or `/epic_run`'s `merge-pr`" |
| `docs/repository-setup/github.md` (permission table ~32–40, prose ~64–74) | Actions read, Code scanning read, Contents write, Pull requests rows: add `gh-tool merge-pr`; Workflows row and the classic-PAT `workflow` bullet: "auto-merge or `merge-pr`"; Code scanning paragraph: `merge-pr` also merges with only a warning |
| `docs/repository-setup/claude-permissions/tool-inventory.md` | new Bash row `mcp-coder gh-tool merge-pr *` — granted only through `/epic_run`'s `allowed-tools`, deliberately not in `settings.local.json` (bot sessions load it). The `checkout-issue-branch` rows (~116, ~138) keep saying it is the only pre-approved `gh-tool` subcommand in `settings.local.json` |
| `docs/repository-setup/claude-permissions/design-concept.md` (~51) | one sentence below the Bash allow-list row: `merge-pr` is not in `settings.local.json` on purpose; `/epic_run` grants it via `allowed-tools`, so merging stays out of the bots' sessions |
| `docs/architecture/architecture.md` (~91) | `workflow_steps/merge.py` is shared by `create_pr`, `fix_ci`, `fix_conflict` **and `gh-tool merge-pr`** |

## HOW / ALGORITHM / DATA

None — prose edits only. Read each target line before editing; if a line has moved, edit the
equivalent sentence.

## Tests

No new tests. `tests/docs/` and `tests/cli/test_help_anti_drift.py` must pass (link checks
included). Run `check_file_size`.
