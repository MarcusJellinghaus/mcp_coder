# Summary — #1905: skills call `mcp-coder watch` directly (incl. `--follow`)

## Goal

`/jenkins_watch` and `/epic_run` start the watcher with `mcp-coder watch …` and arm the Monitor on
`mcp-coder watch --follow <run folder>/watch_<n>.out`, instead of `tools/jenkins_watch.sh` /
`tools/jenkins_watch_follow.sh`. The old launchers, `tools/jenkins_watch_follow.py` and
`tests/tools/test_jenkins_watch_follow.py` stay **byte-for-byte unchanged** as the fallback until #1878.

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Architectural / design changes

- **New stdlib-only module `utils/watch_follow.py`.** A port of `tools/jenkins_watch_follow.py`:
  tails a watch `--output` file, prints its event lines (`EVENT` regex) and stops after the
  `RESULT:` line (`RESULT` regex). Same cursor file (`<file>.cursor`, temp file + `os.replace`,
  `PermissionError` retries, one-time warning), same exit codes (0 / 1 / 3), same injectable
  `sleep` / `parent_alive` and module-level constants (`IDLE_LIMIT_SECONDS` = 2100).
  It imports nothing from `mcp_coder`, so a test can load it by file path. `cli` and `hub` may both
  import `utils`: no tach / import-linter change.
- **Parent check gains an image-name walk.** After the existing venv-launcher skip, ancestors whose
  image (`szExeFile`) is `python.exe`, `pythonw.exe` or `mcp-coder.exe` are skipped up to the first
  that is none of them. This is a pure function `watched_ancestor(start, table)` over a
  `{pid: (ppid, image name)}` table; `make_parent_alive` only collects the table and opens the handle.
  Reason: through `.venv\Scripts\mcp-coder.exe` the chain is base `python.exe` ← venv `python.exe`
  ← `mcp-coder.exe` ← shell; the old one-level skip would watch `mcp-coder.exe`.
- **`mcp-coder watch --follow FILE`.** `cli/commands/watch.py`:
  - one module-level dict `WATCH_DEFAULTS` holds every watch option's default; `configure_watch`
    takes its defaults from it, and `validate_watch` rejects `--follow` combined with any option
    that differs from it (exit 2 via `parser.error`). The global `--log-level` is not in the dict,
    so it stays allowed.
  - `execute_watch` dispatches `--follow` inside its `try` (after the stdout `reconfigure`, before
    `_watch`), so no `hub` module is imported and a crash exits 1 (`run_command` would map it to 2).
- **Regexes vs. formatters, no production link.** A test in `tests/hub/core/watch/` runs a real watch
  scenario and asserts that `watch_follow.EVENT` / `RESULT` match the lines produced by `stamped`,
  `result_text` (`hub/core/watch/lines.py`) and the `  label:` f-string in `Watch._finished`
  (`hub/core/watch/step.py`).
- **Skills call the CLI.** `allowed-tools` gets `"Bash(mcp-coder watch *)"`; the follower entry goes;
  `Bash(tools/jenkins_watch.sh *)` stays for the fallback and `--list` / `--inspect` (mcp_coder-only,
  until #1878). Skill text follows the contract's WX list (`docs/hub/watch-contract.md`).

Accepted cost (from the issue): `mcp-coder watch --follow` starts in about 5 s (`import mcp_coder`)
vs 0.38 s for the old follower; the cursor loses no line, it only delays it.

## Steps

| Step | Commit |
|---|---|
| 1 | `utils/watch_follow.py` + ported tests + walk tests + regex-vs-formatter test |
| 2 | `mcp-coder watch --follow` (CLI option, check, dispatch) + tests + `docs/cli-reference.md` |
| 3 | `.claude/skills/jenkins_watch/SKILL.md` |
| 4 | `.claude/skills/epic_run/SKILL.md` + `.claude/skills/epic_run/watch_list_mode.md` |
| 5 | Other docs: `.claude/CLAUDE.md`, watch contract, repository-setup docs, cheat sheet |

## Files

Created:

- `src/mcp_coder/utils/watch_follow.py`
- `tests/utils/test_watch_follow.py`

Modified:

- `src/mcp_coder/cli/commands/watch.py`
- `tests/cli/commands/test_watch.py`
- `tests/hub/core/watch/test_scenarios_all.py`
- `docs/cli-reference.md`
- `.claude/skills/jenkins_watch/SKILL.md`
- `.claude/skills/epic_run/SKILL.md`
- `.claude/skills/epic_run/watch_list_mode.md`
- `.claude/CLAUDE.md`
- `docs/hub/watch-contract.md`
- `docs/repository-setup/internal.md`
- `docs/repository-setup/claude-permissions/design-concept.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`
- `docs/processes-prompts/claude_cheat_sheet.md`

Not touched (fallback until #1878): `tools/jenkins_watch*.{py,sh,bat}`,
`tests/tools/test_jenkins_watch_follow.py`, `src/mcp_coder/jenkins_tools/`.
Protected, user-only: `.claude/settings.local.json` (`Bash(mcp-coder watch:*)` is added by the user
after merge).
