# Step 4 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Steps 1–3 are done. Docs only; keep each change short and match the implemented behaviour in
`src/mcp_coder/cli/commands/init.py` and `src/mcp_coder/cli/parsers.py`. One commit.

## WHERE / WHAT

- `docs/cli-reference.md` (`### init`): synopsis
  `mcp-coder init [--project-dir PATH] [--just-skills] [--update [--dry-run]]`.
- `docs/cli-details.md` (`## init`):
  - Replace "Existing files are never overwritten; delete a file first to refresh it." with:
    default never overwrites; `--update` overwrites files that differ (line endings ignored
    when comparing), never deletes, prints one line per file (`added`, `overwritten`,
    `unchanged`, `not in source`) plus a summary line with the source path and mcp-coder
    version; review with `git diff` and restore deliberate local changes.
  - `--dry-run` (requires `--update`): prints the plan, writes nothing — no `.claude/` files,
    `.gitignore`, `.mcp-file-access` or config.
  - Update the tool env first: the refresh deploys the installed version's copy.
  - `agents/epic-run-operator.md` and `skills/epic_run/` are never deployed; a copy in the
    target is reported as `not in source`.
  - In the mcp-coder repository itself: `--update` refuses (exit 1), default `init` skips
    the deploy.
  - Add `mcp-coder init --just-skills --update --dry-run` and `--update` lines to the example
    block.
- `docs/repository-setup/README.md`:
  - Line "This is a reminder, not a complete list. `init` never overwrites: delete a deployed
    file to get its current version." → refresh with `mcp-coder init --just-skills --update`
    (preview with `--dry-run`).
  - `.claude/agents/epic-run-operator.md` row: add "not deployed by `init`".
  - New row `.claude/skills/epic_run/` | I | — | — | mcp-coder only; not deployed by `init`
    (routes merges, branch and status writes through `epic-run-operator`).
  - Notes bullet "Re-run `mcp-coder init` … existing files are never overwritten (delete a file
    first to refresh it)" → default keeps existing files; `--update` refreshes them.
- `docs/repository-setup/claude-code.md`:
  - Line 29: mention `mcp-coder init --just-skills --update` (preview with `--dry-run`) to
    refresh deployed skills.
  - `/epic_run` row in the Meta table: add "mcp-coder only; not deployed by `init`".
  - `epic-run-operator.md` bullet under "Deployed automatically by `mcp-coder init`": add
    "not deployed by `init`" to its existing "mcp-coder repository only" note.
- `docs/repository-setup/agent-permissions.md`:
  - "`init` never overwrites: to pick up new agent versions, delete the old agent **and** skill
    files together before re-running it — the supervisors name agents that must exist." →
    `mcp-coder init --just-skills --update` refreshes agents and skills together.
  - "`init` also deploys `epic-run-operator`, but its hook script lives in `tools/hooks/` of
    mcp-coder only: elsewhere its tools prompt." → `init` does not deploy
    `epic-run-operator` or `/epic_run`: both are mcp-coder-only.

## Checks

Search `docs/` for remaining "never overwrite" / "delete a file first" phrasing about `init`
and fix any left.
