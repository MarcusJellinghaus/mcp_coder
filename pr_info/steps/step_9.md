# Step 9 — `reinstall_local.{sh,bat}`: one repo-neutral copy, Git Bash venv fix

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md` exactly.
> Rewrite `tools/reinstall_local.sh` per the algorithm below and make the `.bat` header
> repo-neutral. Bash is not available: do not run the script; review it against the
> constraints listed here. Run the Python checks, produce one commit.

## WHERE
- `tools/reinstall_local.sh`
- `tools/reinstall_local.bat`

## WHAT

### Both files
- Still run `mcp-coder setup --project-dir "<repo>" --refresh`.
- Header and messages must not name a specific repo. Header line 1 becomes
  `Reinstall this repository into its .venv in editable mode (developer convenience).`
  Messages that name the `mcp-coder` *tool* (driver, `pip install "mcp-coder[python]"`) stay.

### `.bat`
Header only (line 2). Nothing else changes.

### `.sh` — constraints (the script is sourced)
- No `shopt`; lowercase with `tr`, never `${x,,}` (macOS bash 3.2).
- `cygpath -u` only behind `command -v cygpath` (Linux/macOS have none).
- Every new variable in the final `unset`; the helper function in `unset -f`.
- Drop `VENV_BIN`.

### `.sh` — helper
```bash
_reinstall_key() {  # <path> -> lowercase POSIX form, for case-insensitive comparison
    local path="$1"
    if command -v cygpath >/dev/null 2>&1; then path="$(cygpath -u "$path")"; fi
    printf '%s' "$path" | tr '[:upper:]' '[:lower:]'
}
```

## ALGORITHM (`.sh`, after computing `REPO_DIR`)
```
_VENV_KEY=$(_reinstall_key "$REPO_DIR/.venv")
_CANDIDATES = "$MCP_CODER_VENV_PATH/mcp-coder" (if set) + newline + $(type -a -P mcp-coder)
for p in _CANDIDATES: skip empty / not -x; skip if $(_reinstall_key "$p") is under "$_VENV_KEY/"; MC=$p; break
no MC -> existing [FAIL] message; return/exit 1.   "$MC" setup ... || [FAIL]; return/exit 1
_ACTIVATE="$REPO_DIR/.venv/Scripts/activate"; [ -f "$_ACTIVATE" ] || _ACTIVATE="$REPO_DIR/.venv/bin/activate"
_ACTIVE=$( [ -n "$VIRTUAL_ENV" ] && _reinstall_key "$VIRTUAL_ENV" ); if set and != _VENV_KEY: deactivate, _ACTIVE=""
if _ACTIVE != _VENV_KEY: source "$_ACTIVATE";  not sourced -> note "source $_ACTIVATE"
```
Skipping everything under `.venv/` covers both `.venv/bin/` and `.venv/Scripts/` (the only
places a venv holds `mcp-coder`). `MCP_CODER_VENV_PATH` stays first in line. Keep the
existing comment explaining why the driver must come from outside the repo venv, updated to
"(.venv/bin or .venv/Scripts)".

Final line:
```bash
unset _SOURCED _SCRIPT_PATH _SCRIPT_DIR REPO_DIR MC p _VENV_KEY _CANDIDATES _ACTIVATE _ACTIVE
unset -f _reinstall_key
```

## DATA
No outputs besides messages; return/exit code 1 on failure.

## Verification
- `read_file` the result and check each constraint above.
- `search_files` for `VENV_BIN|shopt|,,}` in `tools/reinstall_local.sh` → no hits.
- Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`fix(tools): reinstall_local.sh handles Windows venvs and is repo-neutral`
