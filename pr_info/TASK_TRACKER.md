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

### Step 1: `RepoSetting.disabled` and its use in `RepoDialog` — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, mypy, fast pytest, `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 2: `LaunchBotCycle` core — repos, dispatch call, errors, summary, `CYCLES`, guard fixture — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, mypy, lint-imports, fast pytest) — fix all issues
- [x] Commit message prepared

### Step 3: Records → log lines and replacement issues — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, mypy, lint-imports, fast pytest) — fix all issues
- [x] Commit message prepared

### Step 4: Coordinator-side logger levels and warn-once — [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, mypy, fast pytest, `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 5: Registrations — `launch.bot` toolbar toggle and Launch bot repo setting — [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, mypy, lint-imports, fast pytest, `hub_ui_integration`) — fix all issues
- [x] Commit message prepared

### Step 6: Footer segment — last bot cycle — [step_6.md](./steps/step_6.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, mypy, fast pytest) — fix all issues
- [ ] Commit message prepared

### Step 7: Docs — coordinator order, replacement issues, writers — [step_7.md](./steps/step_7.md)

- [ ] Implementation (docs + `issue_cache.py` docstring)
- [ ] Quality checks (pylint, fast pytest) — fix all issues
- [ ] Commit message prepared

### Step 8: `hub_ui_integration` test — Launch bot toggle and repo entry — [step_8.md](./steps/step_8.md)

- [ ] Implementation (tests; production fix only if in scope per step)
- [ ] Quality checks (pylint, mypy, `hub_ui_integration`) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review all changes against the plan and fix findings
- [ ] PR summary prepared
