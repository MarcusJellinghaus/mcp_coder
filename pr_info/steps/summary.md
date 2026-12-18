# Summary — #1917 vscodeclaude: read cmdline only for VS Code processes

## Goal

`_get_vscode_processes` (`src/mcp_coder/workflows/vscodeclaude/detection.py`)
currently asks `psutil.process_iter` for `cmdline` of **every** process
(~371 on a dev box, ~137 of them access-denied at 18–33 ms each), then keeps
only VS Code processes. Switch to a name-first scan: iterate with
`["pid", "name"]` and call `proc.cmdline()` only for processes whose name is in
`VSCODE_PROCESS_NAMES`. Measured warm scan: 2382 ms → 10.8 ms.

## Architectural / design changes

- **No new modules, functions, signatures or data structures.** The change is
  internal to `_get_vscode_processes`; its return type
  (`list[dict[str, Any]]` with `pid` and `cmdline_lower`) and its cache
  (`_vscode_process_cache`) are unchanged.
- **Cmdline read moves from psutil to our loop.** With `attrs`, psutil's
  `Process.as_dict` swallowed `AccessDenied` / `ZombieProcess` (stored `None`).
  Now `proc.cmdline()` raises directly, so the loop's existing
  `except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess)`
  becomes load-bearing and stays exactly as it is.
- **Behaviour change (intended):** a VS Code process whose cmdline cannot be
  read is now left out of the list instead of being returned with an empty
  `cmdline_lower`. The only consumer, `_cmdline_scan`, can never match an empty
  cmdline, so liveness results are unchanged.
- **Guarantee is ours, not psutil's:** "no cmdline read for non-VS Code
  processes" holds for our code; psutil may still read cmdline internally for
  long names on POSIX.
- **Unchanged:** `_get_vscode_pids` (own name-only scan, `"code.exe"` only),
  `capture_detection_snapshot`, `gather_signals`, all callers. The name is
  still read from `proc.info["name"]` (not `proc.name()`), and `pid` from
  `proc.info["pid"]`.

## Files modified

| File | Change |
|------|--------|
| `src/mcp_coder/workflows/vscodeclaude/detection.py` | `_get_vscode_processes`: `attrs` → `["pid", "name"]`, `proc.cmdline()` after the name check, docstring + debug message refreshed |
| `tests/workflows/vscodeclaude/test_detection_probes.py` | 2 existing tests: `cmdline` moved from `.info` to `cmdline.return_value`; 2 new tests |

No files or folders are created besides these `pr_info/steps/` plan files.

## Steps

1. [step_1.md](./step_1.md) — name-first scan in `_get_vscode_processes` with tests (one commit).

No timing assertions in tests (issue decision 4).
