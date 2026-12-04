# Task Status Tracker

## Instructions for LLM

This tracks **Feature Implementation** consisting of multiple **Tasks**.

**Summary:** See [summary.md](./steps/summary.md) for implementation overview.

**How to update tasks:**

1. Change [ ] to [x] when implementation step is fully complete (code + checks pass)
2. Change [x] to [ ] if task needs to be reopened
3. Add brief notes in the linked detail files if needed
4. Keep it simple - just GitHub-style checkboxes

**Task format:**

- [x] = Task complete (code + all checks pass)
- [ ] = Task not complete
- Each task links to a detail file in steps/ folder

---

## Tasks

### Step 1: Shim `checks.file_sizes`, remove `--generate-allowlist`, delete `list_files` wrapper — [step_1.md](./steps/step_1.md)

- [x] Implementation: shim-contract test + CLI test updates; `checks/file_sizes.py` shim, `checks/__init__.py`, `mcp_workspace.py` (delete `list_files`), `tach.toml`, `parsers.py`, CLI handler, `docs/cli-reference.md` flag removal
- [x] Quality checks (pylint, mypy, pytest, tach, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 2: Raw allowlist read (exit 2), `--max-lines` default `None`, `--show-allowlisted` — [step_2.md](./steps/step_2.md)

- [x] Implementation: precondition probe (directory read raises `OSError` on Windows); `_args` helper and tests for show mode, `max_lines=None`, unreadable allowlist; `parsers.py` exclusive group, `_read_allowlist_text`, show mode in handler
- [x] Quality checks (pylint, mypy, pytest, tach, lint-imports) — fix all issues
- [x] Commit message prepared

### Step 3: `--update-allowlist` — [step_3.md](./steps/step_3.md)

- [ ] Implementation: precondition probe (`resolve()` casing, `.gitignore` without git repo); parsing tests and new `tests/cli/commands/test_check_file_sizes_update.py`; `--update-allowlist` in parser, `_split_header`, `_keep_unscanned`, `_update_allowlist` in handler
- [ ] Quality checks (pylint, mypy, pytest, tach, lint-imports) — fix all issues
- [ ] Commit message prepared

### Step 4: Docs and this repo's `.large-files-allowlist` — [step_4.md](./steps/step_4.md)

- [ ] Implementation: `docs/cli-reference.md`, `quality-and-security-checks.md`, `tool-inventory.md`, `refactoring-guide.md`, `repo.md`, `.large-files-allowlist`
- [ ] Quality checks (pytest incl. `tests/docs/test_cli_reference.py`, `check_file_size` with `max_lines=750` and `show_allowlisted`) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review full branch diff against base, address findings
- [ ] PR summary prepared
