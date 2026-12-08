# Summary — #1557 `/epic_run`: accept a list of issues (`--issues`)

## Goal

`/epic_run --issues <N,N,...>` runs a flat list of issues the way `/epic_run <epic>` runs an epic: same analysis lanes, work picker, human steps, watching, merging, stops and writes. `/epic_run <epic>` stays unchanged.

## Architectural / design changes

This is a prose-only change to a Claude Code skill. No Python code, no CLI, no watcher change.

- **Two input modes, one skill.** `$ARGUMENTS` is either an epic number (epic mode) or `--issues <N,N,...>` (list mode; entries `N` or `owner/repo#N`). The two exclude each other.
- **Mapping instead of rewording.** One definition sentence maps the epic vocabulary onto list mode: "sub-issues" (children) = the listed issues, "epic order" = the list order. The rest of the skill text is reused unchanged.
- **List mode isolated in one place.** A single "List mode" bullet in "Flow" holds everything specific to it:
  - the list entries replace the sub-issue read;
  - the epic-only rules are named once (ignore label / assignment, the close offer, the epic parts of the untrusted-text stops and "Writes outside the flow", the title check, "at the epic's end");
  - list membership lives in the journal (`list` / `add` / `drop` lines). There is no status file, and an issue is added only on the user's word.
- **Run key.** Defined once in "Logs": the epic number, or `list<first entry>` with `/` and `#` replaced by `_`. Journal, Bash log and run folder names use it.
- **Watcher per mode.**
  - Epic mode: one `--epic` watcher per session (unchanged).
  - List mode restores the pre-#1643 rules:
    - `--issues` on the open listed issues at a bot step or `status-10`;
    - rebuild the list and restart the watcher on each event and after returning to `main` from a branch step;
    - the same pickup label ending `idle` twice is a stop.
  - Neither mode restarts the watcher after a fast-forward of the base branch.
- **Small additions.** An optional "blocked by" column in the status table. No analysis cap beyond #1641's lanes.

The detailed list-mode watcher rules already live in `.claude/skills/epic_run/watch_list_mode.md` ("Watch list", "Results", `idle` row, `--since`, `--watch-only`), so that file needs no change.

## Files modified

| File | Change |
|---|---|
| `.claude/skills/epic_run/SKILL.md` | Frontmatter `description` / `argument-hint`; intro; "List mode" bullet in "Flow"; watcher restarts in "Flow" and "Branches"; idle-twice stop; "blocked by" column; "Watching" split by mode; run key in "Flow" and "Logs" (step 1) |
| `docs/processes-prompts/claude_cheat_sheet.md` | `/epic_run` row shows `--issues` (step 2) |
| `docs/processes-prompts/development-process.md` | `/epic_run` paragraph shows `--issues` (step 2) |
| `docs/repository-setup/claude-code.md` | `/epic_run` row shows `--issues` (step 2) |

No files are created and no folders are added. `watch_list_mode.md`, the step skills and `allowed-tools` stay unchanged.

## Tests

No new tests: the change is Markdown only, and these existing tests guard it:

- `tests/cli/commands/test_init_deployed_neutral.py`: no Python-specific terms in the skill body.
- `tests/cli/commands/test_init_deployed_paths.py`: a backticked `docs/…` / `tools/…` path needs "in the mcp-coder repository" on the same line.
- `tests/icoder/test_repo_skills.py`: `epic_run` stays user-only, and its grants are unchanged.

## Steps

1. `SKILL.md`: list mode (one commit).
2. Docs: the `--issues` form in the three docs (one commit).
