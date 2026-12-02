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

### Step 1: Neutral merge helpers in `merge.py` — see [step_1.md](./steps/step_1.md)

- [ ] Implementation: `test_merge_helpers.py` first, then `check_ci_on_sha` / `pr_head_sha` / `run_alert_gate` / `squash_merge` / `AlertGateResult` in `merge.py`, `_check_alert_gate` as mapper, `run_auto_merge` uses helpers, `PRFeedback` shim export
- [ ] Quality checks (pylint, pytest, mypy, lint-imports, tach, format, file size) — fix all issues
- [ ] Commit message prepared

### Step 2: `mcp-coder gh-tool merge-pr` command — see [step_2.md](./steps/step_2.md)

- [ ] Implementation: `test_gh_tool_merge_pr.py` + `test_help.py` update first, then `cli/commands/merge_pr.py`, parser, catalog, `main.py` wiring, `docs/cli-reference.md`
- [ ] Quality checks (pylint, pytest, mypy, lint-imports, tach, format, file size) — fix all issues
- [ ] Commit message prepared

### Step 3: `/epic_run` merges through `merge-pr` — see [step_3.md](./steps/step_3.md)

- [ ] Implementation: `.claude/skills/epic_run/SKILL.md` (allowed-tools, Merging section, PR lookup, stops, status table, watching, writes) and `watch_list_mode.md` `done … merged` row
- [ ] Quality checks (pylint, pytest, mypy) — fix all issues
- [ ] Commit message prepared

### Step 4: Docs — `merge-pr` next to auto-merge — see [step_4.md](./steps/step_4.md)

- [ ] Implementation: prose edits in the docs listed in step 4
- [ ] Quality checks (pylint, pytest incl. `tests/docs/`, mypy, file size) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
