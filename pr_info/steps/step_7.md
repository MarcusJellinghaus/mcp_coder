# Step 7: Launchers `claude.bat` / `claude.sh` run the check

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step
(`pr_info/steps/step_7.md`) only. Scripts cannot be tested automatically here;
keep the change to the lines below. Run pylint, mypy and the fast pytest
selection (to confirm nothing else broke), format, and commit once. Do not
touch `claude_local.*` or `icoder_local.bat`.

## WHERE

- `claude.bat`, `claude.sh`
- `docs/environments/environments.md`, `docs/repository-setup/claude-code.md`

## WHAT / HOW

`claude.bat`: new block after the Step 5 env vars, before the
`echo Starting Claude Code with:` lines (delayed expansion is on):

```bat
REM === Step 5b: Project setup check (mcp-coder setup --check) ===
"!MCP_CODER_VENV_PATH!\mcp-coder.exe" setup --check --project-dir "%CD%"
if errorlevel 1 (
    echo.
    set /p "_SETUP_PAUSE=Press Enter to start Claude anyway "
)
```

`claude.sh`: same place (after the Step 5 exports, before the
`echo "Starting Claude Code with:"` lines, so before `exec`):

```sh
# === Step 5b: Project setup check (mcp-coder setup --check) ===
if ! "$MCP_CODER_VENV_PATH/mcp-coder" setup --check --project-dir "$PWD"; then
    echo
    read -r -p "Press Enter to start Claude anyway " _ || true
fi
```

Runs also in the "no project .venv" branch. Exit 0 → no output change.

## ALGORITHM

```
run tool env's mcp-coder setup --check for the current dir
non-zero exit (1 outdated/no record, 2 error, argparse error of an old tool env) -> message already printed -> pause for Enter
then continue as before
```

## DATA

None.

## Docs

- `docs/environments/environments.md`:
  - entry point matrix rows for `claude.bat` / `claude_local.bat` and
    "How `claude.bat` Does It": tool env is discovered from an active
    `VIRTUAL_ENV` that is not the project's `.venv`, else the first
    `mcp-coder` on PATH — not `MCP_CODER_VENV_PATH`; remove the claim that
    `claude_local.bat` finds it the same way as `claude.bat` (read
    `claude_local.bat` and describe what it actually does);
  - `claude.bat` / `claude.sh` run `mcp-coder setup --check` before Claude
    starts and pause with "Press Enter to start Claude anyway" on a non-zero
    exit; also without a project `.venv`;
  - accepted risk: if discovery picks the project `.venv`'s own mcp-coder, the
    printed command names it, and running it makes setup rewrite a running
    executable (blocked on Windows);
  - transition: an existing checkout has no record, so the first launch after
    the upgrade pauses once with "No setup record"; an older tool env rejects
    `--check` (argparse error, pause) — upgrade the tool env.
- `docs/repository-setup/claude-code.md` "Launcher Scripts": `claude.bat` /
  `claude.sh` check the setup; repos with copied launchers can add the same
  block themselves.
