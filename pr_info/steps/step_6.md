# Step 6 — `lychee_check`: check `SECURITY.md`, forward args, add `.sh`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` exactly.
> Update `tools/lychee_check.bat` and create `tools/lychee_check.sh` from mcp-tools-sql's
> copy. No tests. Run the checks, produce one commit.

## WHERE
- Modify: `tools/lychee_check.bat`
- New: `tools/lychee_check.sh`
- Reference: mcp-tools-sql `tools/lychee_check.sh` (`reference_name="mcp-tools-sql"`).
  If it is missing there, write one line to `pr_info/.blocked.txt` and stop.

## WHAT

### `tools/lychee_check.bat`
Last line becomes:
```bat
lychee --offline --include-fragments README.md SECURITY.md "docs/**/*.md" %*
```
Nothing else changes.

### `tools/lychee_check.sh` (new)
Copy mcp-tools-sql's file verbatim: shebang, install comment, `command -v lychee` check, and
```bash
lychee --offline --include-fragments README.md SECURITY.md "docs/**/*.md" "$@"
```
Save with LF line endings. The exec bit is set after merge (needs Bash).

## ALGORITHM
None.

## Verification
- `read_file` both files; confirm `SECURITY.md` and `%*` / `"$@"`.
- Run `run_format_code`, `run_pylint_check`, `run_mypy_check`, fast unit tests.

## Commit
`chore(tools): lychee_check covers SECURITY.md and gains a .sh partner`
