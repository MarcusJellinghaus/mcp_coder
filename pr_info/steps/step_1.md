# Step 1 — Name-first scan in `_get_vscode_processes`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_1.md`) for issue #1917. Follow TDD: update and add the
> tests below first, confirm the new ones fail, then change
> `_get_vscode_processes`. Keep the change minimal: no new helpers, no changes
> to `_get_vscode_pids`, the cache, or callers. This step is exactly one commit.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/detection.py` — function `_get_vscode_processes`
- `tests/workflows/vscodeclaude/test_detection_probes.py` — class `TestVSCodeProcessNameMatching`

## WHAT

Signature unchanged:

```python
def _get_vscode_processes(refresh: bool = False) -> list[dict[str, Any]]:
```

### Tests (write first)

1. **Update** `test_get_vscode_processes_excludes_code_substring` and
   `test_get_vscode_processes_excludes_code_insiders`: remove `"cmdline"` from
   each mock's `.info` dict and set it as `mock.cmdline.return_value = [...]`
   instead (same values). Assertions unchanged.
2. **New** `test_get_vscode_processes_does_not_read_cmdline_of_non_vscode`:
   - `mock_other`: `.info = {"pid": 2002, "name": "my-code-tool.exe"}`
   - `mock_vscode`: `.info = {"pid": 1001, "name": "Code.exe"}`, `cmdline.return_value = [r"C:\...\Code.exe"]`
   - patch `mcp_coder.workflows.vscodeclaude.detection.psutil.process_iter` → `[mock_other, mock_vscode]`
   - assert `mock_other.cmdline.assert_not_called()`, `mock_vscode.cmdline.assert_called_once()`.
   - This test is the guard against `"cmdline"` returning to the `process_iter` attrs.
3. **New** `test_get_vscode_processes_skips_vscode_with_access_denied_cmdline`:
   - `mock_denied`: `.info = {"pid": 1001, "name": "Code.exe"}`, `cmdline.side_effect = psutil.AccessDenied(pid=1001)`
   - `mock_ok`: `.info = {"pid": 1002, "name": "Code.exe"}`, `cmdline.return_value = [r"C:\...\Code.exe", r"C:\Work\My_Repo_42"]`
   - patch `process_iter` → `[mock_denied, mock_ok]`
   - assert result `== [{"pid": 1002, "cmdline_lower": r"c:\...\code.exe c:\work\my_repo_42"}]`
     (build the expected string the same way as the input, lowercased and space-joined).
   - Add `import psutil` to the test module.

The new tests call `clear_vscode_process_cache()` both before and after the
call, so the module-level cache does not keep mock data for later tests (the
existing tests only clear before the call). No timing assertions.

### Implementation

- `psutil.process_iter(["pid", "name", "cmdline"])` → `psutil.process_iter(["pid", "name"])`
- `cmdline = proc.info.get("cmdline") or []` → `cmdline = proc.cmdline()` (still after the name check)
- Keep `proc.info.get("name", "") or ""` and `proc.info.get("pid")` — do **not** use `proc.name()` / `proc.pid` (MagicMock-based tests rely on `.info`).
- Keep `except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess): continue` unchanged — it now catches errors from `cmdline()`, including `AccessDenied` raised after psutil's ~1 s `retry_error_partial_copy` backoff.
- Docstring: state that names come from a name-only scan, `cmdline()` is read only for processes whose name is in `VSCODE_PROCESS_NAMES`, and a VS Code process whose cmdline cannot be read (`AccessDenied`, `NoSuchProcess`, `ZombieProcess`) is left out.
- Debug message `"Scanning VSCode processes (this may be slow on Windows)..."` → `"Scanning VSCode processes..."`.

## HOW

No new imports in `detection.py` (`psutil` already imported). No decorators,
no new call sites. Callers (`capture_detection_snapshot` with `refresh=True`)
are untouched.

## ALGORITHM

```
for proc in psutil.process_iter(["pid", "name"]):
    try:
        if (proc.info name or "").lower() not in VSCODE_PROCESS_NAMES: continue
        cmdline = proc.cmdline()                 # may raise -> skipped
        append {"pid": proc.info pid, "cmdline_lower": " ".join(lower(args))}
    except (NoSuchProcess, AccessDenied, ZombieProcess): continue
cache and return processes
```

## DATA

Return value unchanged: `list[dict[str, Any]]`, each
`{"pid": int, "cmdline_lower": str}`. Difference: VS Code processes with an
unreadable cmdline are absent instead of present with `cmdline_lower == ""`.

## Done when

All four `_get_vscode_processes` tests pass, the project's checks pass, and the
change is committed as one commit.
