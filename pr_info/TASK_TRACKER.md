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

### Step 1: Condensed stall records (Qt-free formatter, wired into the stall logger)

See [step_1.md](./steps/step_1.md)

- [ ] Implementation (tests + production code): `hub/core/stall_text.py`, `wait_for_top_frame` helper, `hub/ui/stall.py`, `run_hub` `loop_code`, docs U7 row
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 2: Diagnostics — JSON only, slim rows, stall summary

See [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code): JSON-only `build_diagnostics`, slim `_row_entry`, `_stalls` summary, docs data-model
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 3: Diagnostics — link data, issue keys as text

See [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code): issue-key tuples as `owner/repo#N` in `to_jsonable`, `_links` adds `components` / `headers` / `members`, docs data-model
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, fix any issues found
- [ ] PR summary prepared
