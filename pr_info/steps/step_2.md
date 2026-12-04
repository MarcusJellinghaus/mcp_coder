# Step 2 — Raw allowlist read (exit 2), `--max-lines` default `None`, `--show-allowlisted`

Read `pr_info/steps/summary.md` first. Step 1 is done.

## LLM prompt

> Implement step 2 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_2.md`.
> Write the tests first, then the implementation. Run pylint, mypy, pytest (fast unit tests,
> `-n auto`), tach and lint-imports; all must pass. Format, then make exactly one commit.

## WHERE

- `src/mcp_coder/cli/parsers.py`
- `src/mcp_coder/cli/commands/check_file_sizes.py`
- `tests/cli/commands/test_check_file_sizes.py`

## WHAT

### Tests first (`tests/cli/commands/test_check_file_sizes.py`)

- Add a module-level helper and use it for every `argparse.Namespace` in the file:

  ```python
  def _args(project_dir: Path | None, **overrides: object) -> argparse.Namespace:
      values = {"project_dir": str(project_dir) if project_dir else None, "max_lines": 600,
                "allowlist_file": ".large-files-allowlist", "show_allowlisted": False}
      values.update(overrides)
      return argparse.Namespace(**values)
  ```

- `test_default_argument_values`: `max_lines is None`, `show_allowlisted is False`.
- `--show-allowlisted` parsing → `call_args.show_allowlisted is True`.
- Handler with `max_lines=None` passes 600 to `check_file_sizes` (mocked).
- Show mode (end-to-end): one 150-line file, one 10-line file, allowlist with both plus a missing
  entry, `max_lines=100`, `show_allowlisted=True` → exit 0; output contains
  `"Allowlisted files (3), limit 100:"`, `"150 lines"`, `"can be removed"`. With
  `max_lines=None` the header says `limit 600`.
- Unreadable allowlist → exit 2, stderr names the allowlist file, parametrized over:
  - UTF-16 file (`write_text("src/a.py\n", encoding="utf-16")`)
  - a directory at the allowlist path
  - `PermissionError` (`patch.object(Path, "read_bytes", side_effect=PermissionError("denied"))`)
  Run each in check mode; additionally run the UTF-16 case with `show_allowlisted=True`.
- Missing allowlist file still passes (existing tests cover it; keep them green).

### Implementation

`parsers.py`:

```python
file_size_parser.add_argument("--max-lines", type=int, default=None,
    help="Maximum lines per file (default: 600; required with --update-allowlist)")
mode = file_size_parser.add_mutually_exclusive_group()
mode.add_argument("--show-allowlisted", action="store_true",
    help="List every allowlist entry with its line count; marks removable entries")
```

`check_file_sizes.py`:

```python
DEFAULT_MAX_LINES = 600

def _read_allowlist_text(path: Path) -> str | None:
    """Return the allowlist text, or None when the file does not exist.

    Raises OSError (directory, permission) and UnicodeDecodeError (not UTF-8);
    upstream load_allowlist would hide them.
    """

def execute_check_file_sizes(args: argparse.Namespace) -> int: ...
```

## ALGORITHM

```
project_dir = resolve; allowlist_path = project_dir / args.allowlist_file
max_lines = DEFAULT_MAX_LINES if args.max_lines is None else args.max_lines
try: _read_allowlist_text(allowlist_path)
except (OSError, UnicodeDecodeError) as exc: print(f"Cannot read allowlist {allowlist_path}: {exc}", file=sys.stderr); return 2
allowlist = load_allowlist(allowlist_path)
if args.show_allowlisted: print(render_allowlisted(project_dir, max_lines, allowlist)); return 0
result = check_file_sizes(...); print(render_output(...)); return 0 if result.passed else 1
```

`_read_allowlist_text`: `try: return path.read_bytes().decode("utf-8") except FileNotFoundError: return None`.
The return value is unused in this step except for raising; step 3 uses it.

## DATA

- Exit codes: check 0/1, show 0, unreadable allowlist 2.

## Precondition

Reading a directory on Windows must raise an `OSError` subclass. Verify with a scratch probe
(`.scratch/test_probe_419.py`, run with `-p no:cacheprovider`, then delete it). If it does not,
write one line to `pr_info/.blocked.txt` and stop.
