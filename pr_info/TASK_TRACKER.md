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

### Step 1: Delete wrapper scripts, inline their commands in CI — [step_1.md](./steps/step_1.md)

- [x] Implementation: delete the 12 wrappers, inline 4 commands in `ci.yml`, fix direct references (`tach.toml`, `dependency_graph.html`, `refactoring-guide.md`, `tool-inventory.md`)
- [x] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [x] Commit message prepared

### Step 2: `read_github_deps.py` — adopt mcp-tools-py's copy, add tests — [step_2.md](./steps/step_2.md)

- [x] Implementation: `tests/tools/test_read_github_deps.py` first, then `main(project_dir)` in `tools/read_github_deps.py`
- [x] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [x] Commit message prepared

### Step 3: `ci_coverage_summary.py` — `ROOT_PACKAGE` and `src.` prefix fix — [step_3.md](./steps/step_3.md)

- [x] Implementation: update `src.mcp_coder.*` tests first, then `ROOT_PACKAGE` + `top_level_package_name`
- [x] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [x] Commit message prepared

### Step 4: `tach_docs.py` — insert tach's real diagram, fail on tach errors — [step_4.md](./steps/step_4.md)

- [ ] Implementation: `out_dir` fixture + 3 new tests first, then f-string template, `check=True`, `main() -> int` error handling
- [ ] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

### Step 5: `pydeps_graph.{sh,bat}` fixes and dependency-graph readme — [step_5.md](./steps/step_5.md)

- [ ] Implementation: stderr out of `.dot`, drop HTML-renders-DOT lines, `.bat` `where pydeps` check, `readme.md` rows
- [ ] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

### Step 6: `lychee_check` — check `SECURITY.md`, forward args, add `.sh` — [step_6.md](./steps/step_6.md)

- [ ] Implementation: update `lychee_check.bat`, create `lychee_check.sh` from mcp-tools-sql
- [ ] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

### Step 7: `test_profiler.bat` — escape parentheses inside the `if` block — [step_7.md](./steps/step_7.md)

- [ ] Implementation: escape `(` / `)` in the WARNING echo
- [ ] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

### Step 8: Repo-neutral headers — `forbidden_calls_check`, `tools/__init__.py` — [step_8.md](./steps/step_8.md)

- [ ] Implementation: replace header comments in `forbidden_calls_check.{sh,bat}` and the `tools/__init__.py` docstring
- [ ] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

### Step 9: `reinstall_local.{sh,bat}` — repo-neutral, Git Bash venv fix — [step_9.md](./steps/step_9.md)

- [ ] Implementation: rewrite `reinstall_local.sh` per algorithm (`_reinstall_key`, candidates, activate path, unset), repo-neutral `.bat` header
- [ ] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

### Step 10: Shared-files table (`README.md`) and `internal.md` — [step_10.md](./steps/step_10.md)

- [ ] Implementation: replace `tools/` rows in `docs/repository-setup/README.md`, remove moved rows from `internal.md`
- [ ] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

### Step 11: `python.md` CI table and `github.md` CI template — [step_11.md](./steps/step_11.md)

- [ ] Implementation: one CI table (check → MCP tool → CI command), trim "Development Tools", fix `github.md` CI example
- [ ] Quality checks (format, pylint, mypy, fast unit tests) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against `main`, address findings
- [ ] PR summary prepared (incl. the manual post-merge tasks from `summary.md`)
