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

### Step 1: Toolbar toggles as raised push buttons in labelled groups — [step_1.md](./steps/step_1.md)

- [ ] Implementation: tests + `ToolbarToggle.kind` / `group`, `toggle_text`, `QPushButton` rendering with group labels, `toggle_colours` + checked rules in `apply_chrome`, docs row
- [ ] Quality checks (format, mypy, ruff, unit + `hub_ui_integration` tests listed in step) — fix all issues
- [ ] Commit message prepared

### Step 2: Refresh button (⟳), F5 / Shift+F5, footer busy slot — [step_2.md](./steps/step_2.md)

- [ ] Implementation: tests + `HubEngineLike.refresh`, `FakeEngine.refresh`, refresh `QAction`s / toolbar button / View menu, footer `set_busy`, removal of registry refresh actions + menu entries, docs row
- [ ] Quality checks (format, mypy, ruff, lint-imports, listed tests, full unit suite, file size) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
