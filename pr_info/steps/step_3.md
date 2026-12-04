# Step 3 — `--update-allowlist`

Read `pr_info/steps/summary.md` first (section "Handler design"). Steps 1–2 are done.

## LLM prompt

> Implement step 3 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_3.md`.
> Write the tests first, then the implementation. Run pylint, mypy, pytest (fast unit tests,
> `-n auto`), tach and lint-imports; all must pass. Format, then make exactly one commit.

## WHERE

- `src/mcp_coder/cli/parsers.py` — add `--update-allowlist` to the existing mutually exclusive group
- `src/mcp_coder/cli/commands/check_file_sizes.py`
- `tests/cli/commands/test_check_file_sizes.py` — `_args` gains `update_allowlist=False`; parsing tests
- `tests/cli/commands/test_check_file_sizes_update.py` — new

## WHAT

### Tests first

In `test_check_file_sizes.py`: `test_default_argument_values` asserts `update_allowlist is False`;
`--update-allowlist --max-lines 750` parses to `update_allowlist is True`;
`--update-allowlist --show-allowlisted` → `SystemExit` with code 2.

New `test_check_file_sizes_update.py` (real files in `tmp_path`, `max_lines=100`, helper
`_big(path)` writes 150 lines, `_small(path)` writes 10 lines). Each test asserts exit code,
file content and stdout/stderr:

1. Header kept verbatim (comment lines + blank lines), entries sorted, an under-limit entry removed,
   output lists `- <entry>`.
2. BOM: file `b"\xef\xbb\xbf# header\nsrc/big.py\n"` with `src/big.py` big → rewritten, no BOM,
   `# header` still a comment, exit 0.
3. Dropped entries (parametrize): missing file, `./src/big.py` (file is big → comes back as
   `src/big.py`), a directory, an under-limit file, `../outside.py`.
4. Gitignored kept: `.gitignore` with `vendor/`, big `vendor/lib.py`, entry `vendor/lib.py` → kept.
5. Unreadable kept: `src/blob.bin` with invalid UTF-8 bytes, entry kept.
6. Additions: two new big files appear sorted, output lists `+ <path>`.
7. Reformat only: entries unsorted / duplicated → rewritten sorted, output says `reformatted`.
8. Up to date: current file already correct → bytes and `st_mtime_ns` unchanged, output says `up to date`.
9. CRLF file stays CRLF after a rewrite.
10. Missing allowlist + violations → created; header contains `--update-allowlist`; entries present.
11. Missing allowlist + no violations → file not created, output says no allowlist is needed.
12. `max_lines=None` → exit 2, stderr mentions `--max-lines`, file untouched.
13. `allowlist_file="../outside.txt"` → exit 2, nothing written.
14. Write error: `patch("mcp_coder.cli.commands.check_file_sizes.write_repo_text", side_effect=OSError("disk"))` → exit 2, stderr message.
15. `#` in path: existing allowlist with a header only (`# header\n`), big `src/a#b.py` → stderr
    warning naming it, not written, file unchanged; a second run reports up to date. (Without an
    existing file the handler prints "no allowlist is needed" instead.)
16. Windows only (`pytest.mark.skipif(sys.platform != "win32")`): entry `SRC/big.py` for `src/big.py` → dropped and re-added as `src/big.py`.

### Implementation (`check_file_sizes.py`)

New imports: `sys`; `count_lines` from `mcp_coder.checks.file_sizes`;
`is_path_gitignored` from `mcp_coder.mcp_workspace`; `check_path_within` from
`mcp_coder.utils.fs`; `write_repo_text` from `mcp_coder.utils.text_io`.

```python
_DEFAULT_HEADER = (
    "# Large files allowlist - files allowed to exceed the line limit\n"
    "# update with: mcp-coder check file-size --update-allowlist --max-lines <N>\n"
    "\n"
)

def _split_header(text: str) -> str:
    """Leading comment and blank lines up to the first entry, verbatim (LF text)."""

def _keep_unscanned(entry: str, project_dir: Path) -> bool:
    """True for an entry the scan cannot see that must stay allowlisted."""

def _update_allowlist(project_dir: Path, allowlist_path: Path,
                      text: str | None, max_lines: int) -> int:
    """Rewrite the allowlist; return 0, or 2 on a write error."""
```

In `execute_check_file_sizes`, when `args.update_allowlist`, **before** reading the file:
- `args.max_lines is None` → stderr `"--update-allowlist requires --max-lines (CI uses 750)"`, return 2.
- `check_path_within(args.allowlist_file, project_dir)`; `ValueError`/`OSError` → stderr, return 2.

Then read (step 2 error handling) and `return _update_allowlist(project_dir, allowlist_path, text, args.max_lines)`.

## ALGORITHM

`_split_header`: iterate `text.splitlines(keepends=True)`; stop at the first line whose `strip()`
is non-empty and does not start with `#`; join the earlier lines; append `"\n"` if non-empty and
not ending with one.

`_keep_unscanned`:
```
path = project_dir / entry
try: canonical = path.resolve().relative_to(project_dir.resolve()).as_posix() == entry
except (ValueError, OSError): return False
return canonical and path.is_file() and (is_path_gitignored(entry, project_dir) or count_lines(path) == -1)
```

`_update_allowlist`:
```
current = normalise line endings of (text or "")          # BOM kept
old = {e.removeprefix("\ufeff") for e in load_allowlist(allowlist_path)} - {""}
result = check_file_sizes(project_dir, max_lines, old); stale = set(result.stale_entries)
kept = (old - stale) | {e for e in stale if _keep_unscanned(e, project_dir)}
for p in violation paths containing "#": warn on stderr;  new = kept | other violation paths
if text is None and not new: print no-allowlist-needed; return 0
header = _DEFAULT_HEADER if text is None else _split_header(current.removeprefix("\ufeff"))
computed = header + "".join(f"{e}\n" for e in sorted(new))
if computed == current: print up to date; return 0
write_repo_text(allowlist_path, computed)   # (OSError, UnicodeEncodeError) -> stderr, return 2
print "Updated <file>:" then "  + e" for sorted(new - old), "  - e" for sorted(old - new); "reformatted" if both empty
```

Normalise line endings with `text.replace("\r\n", "\n").replace("\r", "\n")`.

## DATA

- Exit codes in update mode: 0 (updated, up to date, nothing needed), 2 (missing `--max-lines`,
  path outside project, unreadable allowlist, write error).
- File written as UTF-8 without BOM, dominant line ending of the existing file, else LF.

## Precondition

Test 16 relies on `Path.resolve()` returning the on-disk casing on Windows, and test 4 relies on
upstream `list_files` honouring `.gitignore` in a `tmp_path` without `git init`. Verify both with a
scratch probe (`.scratch/test_probe_419.py`, delete afterwards). If `resolve()` does not return the
real casing, write one line to `pr_info/.blocked.txt` and stop. If `.gitignore` needs a git repo,
run `git init` in the test via `mcp_coder.utils.subprocess_runner.execute_command` — not `subprocess`.
