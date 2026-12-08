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

### Step 1: Column order, tree decoration in Title, `double_click` as id tuple
See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 2: Hold markers split by cause + Issue tooltip
See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 3: Relation symbols in the Title of group children
See [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 4: Footer items carry id and zone
See [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 5: Bot summary and Jenkins footer texts
See [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 6: Reopen eligibility (`IssueState.is_ineligible`, `reopen_refusal`)
See [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 7: Session column and cell
See [step_7.md](./steps/step_7.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 8: Show session (bring the VS Code window to front)
See [step_8.md](./steps/step_8.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 9: Reopen a closed session
See [step_9.md](./steps/step_9.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 10: Footer widget with three zones
See [step_10.md](./steps/step_10.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 11: Window chrome
See [step_11.md](./steps/step_11.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 12: Tree-wide cell delegate and taller rows
See [step_12.md](./steps/step_12.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 13: Status chip
See [step_13.md](./steps/step_13.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 14: Link cells
See [step_14.md](./steps/step_14.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 15: Group header band and bold
See [step_15.md](./steps/step_15.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 16: Fit-to-screen and View → Reset layout
See [step_16.md](./steps/step_16.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 17: Zoom
See [step_17.md](./steps/step_17.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 18: Legend and Help → Legend
See [step_18.md](./steps/step_18.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

### Step 19: Repos dialog as a table
See [step_19.md](./steps/step_19.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (format, mypy, ruff, pytest incl. `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and fix findings
- [ ] Manual checks on real Windows (chrome tint, row hover, glyph rendering, Show session on a minimised window) — see [summary.md](./steps/summary.md)
- [ ] PR summary prepared
