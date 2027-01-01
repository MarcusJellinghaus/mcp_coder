# Step 5: macOS module (silent check and `code --status`)

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_5.md`, then implement step 5 of
> issue #2046 (section "1. Window detection on macOS" and "Constraints & Rationale").
> Write the tests first, then the module. Nothing calls it yet.

## WHERE

- `src/mcp_coder/workflows/vscodeclaude/macos_windows.py` (new)
- `types.py`: `WindowCheck = Literal["closed", "possibly_open", "cant_tell"]`
- Tests: `tests/workflows/vscodeclaude/test_macos_windows.py`,
  `_code_status_samples.py` (new)

## WHAT

```python
@dataclass(frozen=True)
class OpenWorkspaces:
    targets: frozenset[str]      # resolved, casefolded paths
    complete: bool               # False: something could not be read or identified
    code_app: Path | None        # ".../Visual Studio Code.app"

@dataclass(frozen=True)
class CodeStatus:
    window_titles: tuple[str, ...]
    has_process_list: bool

def scan_open_workspaces() -> OpenWorkspaces
def check_window(scan: OpenWorkspaces, workspace_file: Path) -> WindowCheck
def read_code_status(code_app: Path | None) -> CodeStatus | None   # None = can't tell
```

## HOW

- `psutil` only; do not use `_get_vscode_processes`; do not import `detection`.
- `execute_subprocess`, `CommandOptions`, `prepare_env` from
  `mcp_coder.utils.subprocess_runner`.

## ALGORITHM

Scan:
```
for proc in psutil.process_iter(["name"]) with name == "Code":
    files = proc.open_files()      # NoSuchProcess: skip; AccessDenied/OSError: incomplete
    keep .../Code/User/workspaceStorage/<id>/state.vscdb
    id numeric or not hex: ignore
    uri = workspace.json "workspace" or "folder"   # unreadable: incomplete
    file URI: add url2pathname(path), realpath, casefold   (other schemes never match)
    code_app = the ".app" parent of proc.exe()     # failure leaves None
```
`check_window`: path in targets -> `possibly_open`; elif not complete -> `cant_tell`;
else `closed` (also without any `Code` process).

Status:
```
cmd = [code_app / "Contents/Resources/app/bin/code", "--status"]
env_remove = [k for k in prepare_env(cmd, None, None) if k not in ("PATH", "HOME")]
run with timeout 10 s; ignore exit code; timeout or execution_error -> None
titles = lines "|  Window (<title>)", greedy up to the last ")"
no titles and no process-list header -> None
log only the window titles, at DEBUG; never stdout
```

## DATA

The sample module holds: output with session windows, output without any `Window (` line,
and unknown output. Use recorded output if `_code_status_samples.py` or the issue already
contains it. Otherwise write samples from the line quoted in the issue and the header
`CPU %	Mem MB	   PID	Process`, and say in the module docstring that they are hand-written
and the header is unverified.

## TESTS

- Scan with faked `psutil` and `tmp_path`: every row of the issue's silent-check table;
  numeric ids; `globalStorage` / `sharedStorage`; percent-encoded URI; case difference;
  symlink; `AccessDenied`; bad `workspace.json`.
- Status: titles containing `)`; header without window; unknown output; timeout; missing
  `code`; the built environment contains only `PATH` and `HOME`; process lines never
  appear in `caplog`.
- Integration tests: none.
