# Step 10 — Docs

## LLM prompt

> Read `pr_info/steps/summary.md` and this file. Implement step 10 only: update the four
> docs files below so they describe the behaviour implemented in steps 1–9. No code
> changes. Run the fast unit tests (`-n auto`, integration markers excluded; `tests/docs`
> may check links). One commit.

## WHERE / WHAT

### `docs/repository-setup/claude-code.md`
- The paragraph above the launcher block: `setup --check` exit codes 0/10/11; `10`
  pauses, `11` stops, any other code stops `claude.bat`/`claude.sh` ("fix or upgrade the
  tool env").
- Replace the `.bat` and `.sh` blocks with the new ones from `claude.bat` / `claude.sh`.
- One sentence: copied blocks using `if errorlevel 1` / `if !` treat `10` and `11` as
  pause-and-continue until replaced.

### `docs/environments/environments.md`
- Entry-point table: `claude.bat` / `claude.sh` row and the `claude_local.bat` row (now
  runs `setup --check`).
- "How `.vscodeclaude_start.bat` Does It": new first step — when Claude will start, the
  Claude settings are scanned; a guarded key prints the finding, pauses and ends the session.
- "How `claude.bat` Does It" step 3: exact codes (0 start, 10 pause, 11 stop, other stop).
- "Transition after upgrading": replace the old-tool-env "pause" sentence (an older tool
  env now stops the launcher with "setup check could not run (exit N)"); note a
  pre-change tool env returning 1 on outdated/no record also stops until upgraded.
- "How `claude_local.bat` Does It": replace "It does not run the setup check" — it runs
  it; 10 pauses with the `tools\reinstall_local.bat` hint, 11 stops, other codes pause.
- New short subsection "Claude settings must not set launcher variables": the guarded
  variables, the sources scanned, where the check runs (launchers via `setup --check`,
  Claude provider, `session_setup`, iCoder, verify), why `MCP_TIMEOUT`/`PATH` are not
  guarded, and the "after upgrade: remove guarded keys from agent settings first" note.

### `docs/configuration/setup.md`
- "Check the config" section: exit codes 0/10/11 and that the Claude settings env check
  is part of `--check`.

### `docs/cli-reference.md`
- `setup` section: the `--check` exit-code table becomes 0/10/11 (`--check --refresh`
  stays argparse exit 2).
- `verify` section: the PROJECT section has a `Claude settings` `[ERR]` row per guarded
  key (any provider; with the Claude provider the `--settings` file is included and LLM
  TEST is skipped), which fails verify.
