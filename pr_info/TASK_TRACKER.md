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

### Step 1: Shared source filter, mcp-coder-only exclusions, repo marker, default-mode self-guard

See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code): `MCP_CODER_ONLY`, `_is_mcp_coder_repo`, `_source_files`; `_deploy_skills`, `_find_claude_source_dir` and the `execute_init` self-guard use them
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: `normalize_line_endings` shim and `_update_skills`

See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code): `utils.fs` re-export (+ shim test, CLAUDE.md table row), `_update_skills` with `TestUpdateSkills`
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: CLI wiring — `--update`, `--dry-run`, refusal on the mcp-coder repo, reminder

See [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code): parser flags, `--dry-run` requires `--update` in `main()`, `execute_init` update / dry run / refusal, `_GENERIC_REMINDER` text
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: Docs

See [step_4.md](./steps/step_4.md)

- [ ] Implementation: `cli-reference.md`, `cli-details.md`, `repository-setup/README.md`, `claude-code.md`, `agent-permissions.md`; no stale "never overwrite" / "delete a file first" phrasing about `init` left in `docs/`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and fix any findings
- [ ] PR summary prepared
