# Summary — #419 check file-size: use mcp-workspace's implementation, replace `--generate-allowlist` with `--update-allowlist`

## Goal

- `mcp_coder.checks.file_sizes` stops being a drifted copy and becomes a thin re-export of
  `mcp_workspace.checks.file_sizes`, the module behind the `check_file_size` MCP tool. CLI and
  MCP tool then give identical results for the same allowlist.
- `--generate-allowlist` (print-only, invited `> .large-files-allowlist`) is removed.
- New `--update-allowlist` rewrites the allowlist in place, keeping its header.
- New `--show-allowlisted` lists every allowlist entry with its size (upstream `render_allowlisted`).
- An unreadable allowlist exits 2 with a message instead of a traceback.

## Architectural / design changes

| Area | Before | After |
|---|---|---|
| `mcp_coder.checks.file_sizes` | Own implementation (OS-native paths, no inline-comment stripping, no report caps) | Shim re-exporting 7 upstream names, like `checks/branch_status.py` |
| `mcp_coder.checks` package `__init__` | Re-exports file-size names | Re-exports only `collect_branch_status` (nothing imported file-size names from the package) |
| `mcp_coder.mcp_workspace.list_files` | Wrapper muting upstream logging; only caller was the old copy | Deleted |
| tach `mcp_coder.checks` | depends on `mcp_coder.mcp_workspace` | dependency removed (the shim imports the external `mcp_workspace` package, as `branch_status` already does) |
| CLI output wording | Local wording | Upstream wording: `passed: all N files are within X lines`, `Allowlisted files: M`, stale entries on pass and fail, caps of 50, forward-slash paths |
| `--max-lines` | default 600 | default `None`; the handler resolves to 600 except in update mode, which requires it |
| Modes | check, generate | check (exit 0/1), `--show-allowlisted` (exit 0), `--update-allowlist` (exit 0, 2 on error); the two flags are mutually exclusive |

All new logic lives in the CLI handler `cli/commands/check_file_sizes.py` (the checks module must
contain no implementation). No new production module.

### Handler design (KISS)

- **One raw read** in every mode: `path.read_bytes().decode("utf-8")`. `FileNotFoundError` → no
  allowlist (`None`); other `OSError` (directory, permission) or `UnicodeDecodeError` (UTF-16) →
  stderr message naming the file, exit 2. Needed because upstream `load_allowlist` silently
  returns an empty set for a directory and swallows `OSError`. Entries are still parsed by
  upstream `load_allowlist` so CLI and MCP tool agree.
- **Update mode** uses one `check_file_sizes` run:
  - `old` = `load_allowlist` entries with a leading U+FEFF removed, minus `""`.
  - kept = `old − stale` ∪ stale entries passing `_keep_unscanned` (canonical spelling, existing
    file, and gitignored or unreadable).
  - new = kept ∪ violation paths (paths containing `#` get a stderr warning and are not written:
    upstream cuts entries at `#`, so they could never match).
  - text = header + sorted entries, one per line. Compared with the current text (line endings
    normalised, BOM kept so a BOM counts as a difference). Equal → untouched. Different → one
    `write_repo_text` (keeps the file's dominant line ending, writes UTF-8 without BOM).
- **BOM handling without a flag:** the header is parsed from the text with the BOM removed; the
  comparison uses the text with the BOM, so a BOM file always differs and is rewritten without it.
- **`_keep_unscanned` containment:** `(project_dir / e).resolve().relative_to(root).as_posix() == e`
  already rejects paths outside the project, `..`, `./x`, `a//b`, wrong case, and (via the caught
  `ValueError`/`OSError`) NUL bytes and symlink loops — so a separate `check_path_within` call per
  entry is not needed. The allowlist *file* path itself is checked with `check_path_within`.

### Decisions taken where the issue was silent

- A new violation containing `#` is warned about on stderr and **not** written: such a path
  cannot be allowlisted. Written, `load_allowlist` would cut it to a stale prefix; the next
  update would rebuild the same text and report "up to date", yet the check would still fail.
- Update mode prints only the change report, not the check report.

## Files

### Modified

- `src/mcp_coder/checks/file_sizes.py` — becomes the shim
- `src/mcp_coder/checks/__init__.py` — drop file-size re-exports
- `src/mcp_coder/mcp_workspace.py` — delete `list_files` wrapper, update docstring
- `tach.toml` — drop `checks → mcp_coder.mcp_workspace`, update the `mcp_coder.mcp_workspace` comment
- `src/mcp_coder/cli/parsers.py` — remove `--generate-allowlist`, `--max-lines` default `None`, exclusive group with `--update-allowlist` / `--show-allowlisted`
- `src/mcp_coder/cli/commands/check_file_sizes.py` — raw read, show mode, update mode
- `tests/checks/test_file_sizes.py` — replaced by a shim-contract test
- `tests/cli/commands/test_check_file_sizes.py` — adapted to upstream output, new attributes, show / unreadable tests
- `docs/cli-reference.md` — `check file-size` section
- `docs/repository-setup/quality-and-security-checks.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`
- `docs/processes-prompts/refactoring-guide.md`
- `docs/repository-setup/repo.md`
- `.large-files-allowlist` — new header, drop `docs/cli-reference.md` if ≤ 750 lines
- `.importlinter` — add `mcp_coder.checks.file_sizes -> mcp_workspace` to the `mcp_workspace_isolation`
  contract (#1350 landed first, so #419 adds the entry)

### Created

- `tests/cli/commands/test_check_file_sizes_update.py` — `--update-allowlist` tests (the existing test file would exceed 750 lines)

### Not changed

- mcp-workspace

## Steps

1. Shim, remove `--generate-allowlist`, delete `list_files` wrapper — `step_1.md`
2. Raw allowlist read (exit 2), `--max-lines` default `None`, `--show-allowlisted` — `step_2.md`
3. `--update-allowlist` — `step_3.md`
4. Docs and this repo's `.large-files-allowlist` — `step_4.md`
