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

### Step 1: Label catalogue — `failure`, `session_eligible`, `ignore_specs` ([step_1.md](./steps/step_1.md))

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 2: Links builder, part 1 — refs, graph, group keys, headers, epics, progress ([step_2.md](./steps/step_2.md))

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 3: Links builder, part 2 — blocking, open blockers, next in epic, next to pick ([step_3.md](./steps/step_3.md))

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, mypy, pytest) — fix all issues
- [x] Commit message prepared

### Step 4: Rows and view modes — groups scope, `group_members` selector, two view modes ([step_4.md](./steps/step_4.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 5: Hold contributor — `LabelHold`, `BlockerHold`, why-lines ([step_5.md](./steps/step_5.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 6: Held marker in the Issue cell ([step_6.md](./steps/step_6.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 7: `RowDraft.rank` and the priority contributor ([step_7.md](./steps/step_7.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 8: Epic contributor — why-lines ([step_8.md](./steps/step_8.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

### Step 9: `WorkGroupGrouper` ([step_9.md](./steps/step_9.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 10: `tree_model.index_of` fix and `hub_ui_integration` tests ([step_10.md](./steps/step_10.md))

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 11: Doc fixes ([step_11.md](./steps/step_11.md))

- [ ] Implementation (doc updates)
- [ ] Quality checks (pylint, mypy, pytest) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
