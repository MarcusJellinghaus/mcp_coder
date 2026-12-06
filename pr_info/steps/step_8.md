# Step 8 — `.sh` launchers + bash tests

## LLM prompt

> Read `pr_info/steps/summary.md` (section 4) and this file. Implement step 8 only: write
> `tests/launchers/test_launchers_bash.py` first, then update `claude.sh` and add the
> block to `claude_local.sh`. Run pylint, mypy and the fast unit tests (`-n auto`,
> integration markers excluded); all must pass. One commit.

## WHERE

- `claude.sh` (replace Step 5b), `claude_local.sh` (add block after "Step 6: Set env vars", before "Step 7")
- `tests/launchers/test_launchers_bash.py` (new)

## WHAT — `claude.sh` block

```bash
# === Step 5b: Project setup check (mcp-coder setup --check) ===
# Exit codes: 0 OK, 10 warnings, 11 a Claude settings file overrides a launcher variable.
"$MCP_CODER_VENV_PATH/mcp-coder" setup --check --project-dir "$PWD"
rc=$?
case "$rc" in
    0) ;;
    10)
        echo
        read -r -p "Press Enter to start Claude anyway " _ || true
        ;;
    11)
        echo "ERROR: Claude not started - remove the key named above from the Claude settings file."
        exit 1
        ;;
    *)
        echo "ERROR: setup check could not run (exit $rc), fix or upgrade the tool env"
        exit 1
        ;;
esac
```

`claude_local.sh` — same shape, with:
- `10`: `echo "Update the project env with: tools/reinstall_local.sh"` before the pause
- `*`: `echo "WARNING: setup check could not run (exit $rc)"` then the same pause (no exit)
- `11`: same as `claude.sh`

## HOW

- Plain call then `rc=$?` — `if ! cmd` loses the code. `set -u` is on, `set -e` is not,
  so a non-zero exit does not abort the script.

## Tests (first) — `tests/launchers/test_launchers_bash.py`

`pytestmark = skipif(sys.platform == "win32" or shutil.which("bash") is None)` (on Windows
the `bash` on PATH may be WSL's, with other paths).

Helper `_run(tmp_path, launcher, setup_rc) -> tuple[int, str]` via `execute_subprocess(["bash", str(script)], CommandOptions(cwd=..., env=..., input_data="\n", timeout_seconds=60))`:
- copy the launcher from the repo root into the project dir unchanged
- executable stubs (`chmod 0o755`): `mcp-coder` (`[ "$1" = setup ] && exit {setup_rc}; exit 0`),
  `mcp-workspace` (`echo stub`), and a `CLAUDE_BIN` stub echoing `CLAUDE_STUB`
- `claude.sh`: stubs in `tmp_path/tool/bin`, env `VIRTUAL_ENV=tmp_path/tool`
- `claude_local.sh`: stubs in `proj/.venv/bin` plus `proj/.venv/bin/activate`
  (`export VIRTUAL_ENV=...; export PATH="$VIRTUAL_ENV/bin:$PATH"`); `env_remove=["VIRTUAL_ENV"]`
- env `TERM=dumb`, `CLAUDE_BIN=<stub>`

Cases (same matrix as step 7): `0`, `10` (+ `tools/reinstall_local.sh` for local), `11`,
`2` (fail closed for `claude.sh`, pause + start for `claude_local.sh`).
