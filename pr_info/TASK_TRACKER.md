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

### Step 1: `mcp-coder hub` command, minimal `run_hub`, contracts, deptry, CLI docs — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, lint-imports, tach, vulture) — fix all issues
- [x] Commit message prepared

### Step 2: Hub design doc fixes (architecture §3 / §8, data-model) — [step_2.md](./steps/step_2.md)

- [x] Implementation (doc changes)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Engine Protocols and `FakeEngine` extension — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff) — fix all issues
- [x] Commit message prepared

### Step 4: Snapshot bridge (latest-wins, `invoke`) — [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [x] Commit message prepared

### Step 5: Tree model: structure, incremental updates, sort, display text — [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [x] Commit message prepared

### Step 6: Tree model: colours and tooltips — [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [x] Commit message prepared

### Step 7: Inline-button delegate — [step_7.md](./steps/step_7.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [x] Commit message prepared

### Step 8: Scale test (10,000 rows) — [step_8.md](./steps/step_8.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 9: Main window: tree, column chooser, footer, window API, close hooks, `hub_window` fixture — [step_9.md](./steps/step_9.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 10: Window action path: context menu, inline, double-click, status bar, `UI_ACTIONS` — [step_10.md](./steps/step_10.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 11: Window chrome: toolbar, view modes, toggles, menus, docks, UI extensions — [step_11.md](./steps/step_11.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 12: Persistence (`hub.json` table / window state) — [step_12.md](./steps/step_12.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 13: Repos… action and repo settings dialog — [step_13.md](./steps/step_13.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 14: `run_hub` wiring: window, Ctrl+C, `aboutToQuit` — [step_14.md](./steps/step_14.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 15: `hub.log` and root logger level — [step_15.md](./steps/step_15.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 16: Single-instance lock — [step_16.md](./steps/step_16.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 17: `open_path` and Open config — [step_17.md](./steps/step_17.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

### Step 18: Run verify — [step_18.md](./steps/step_18.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `hub_ui_integration`, mypy, ruff) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch, address findings
- [ ] PR summary prepared
