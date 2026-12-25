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

### Step 1: `LinkIndex.closed_groups` — the closed-issue → group map

See [step_1.md](./steps/step_1.md).

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: the grouper places closed rows by `closed_groups`

See [step_2.md](./steps/step_2.md).

- [x] Implementation (tests + production code)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: a collapsed closed-epic group stays collapsed

See [step_3.md](./steps/step_3.md). The new tests carry `hub_ui_integration`; run `tests/hub/ui/test_expansion.py` with that marker.

- [ ] Implementation (tests + production code)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: docs

See [step_4.md](./steps/step_4.md).

- [ ] Implementation (docs)
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and fix findings
- [ ] PR summary prepared
