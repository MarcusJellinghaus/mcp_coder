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

### Step 1: Contract and `/jenkins_watch` skill (docs only)

See [step_1.md](./steps/step_1.md)

- [ ] Implementation: update `docs/hub/watch-contract.md` (timers, line formats, WX-40–WX-42, WC rows, new WC-96–WC-99) and `.claude/skills/jenkins_watch/SKILL.md`
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 2: Label lines — no `A → A`, GitHub-read duplicate suppressed

See [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code): `EntryState.logged`, `_finished`, `_label_line`; WC-97 test and updated expectations
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 3: Unnamed running build held until named

See [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code): `named()` in `builds.py`, `_build_lines`, `EpicWatch._baseline`; WC-96 tests
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 4: `EVENT: done` once per entry

See [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests + production code): `_fresh(("done", entry.key))` in `EpicWatch._label_event`; WC-99 test
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 5: `waiting:` line — cause, wait start, `waiting since`

See [step_5.md](./steps/step_5.md)

- [ ] Implementation (tests + production code): `waiting_cause()`, `waiting_line()`, `wait_start()`, `EntryState.wait_from`, `WatchChecks._waiting()`, `_row_checks`, `EpicWatch._row_event`; WC-76 extension, WC-98 tests, `waiting since` expectations
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

### Step 6: Epic quiet-period line

See [step_6.md](./steps/step_6.md)

- [ ] Implementation (tests + production code): `QUIET_LINE_AFTER`, `EpicWatch.step` override with `_said_at`; WC-74/WC-84 and other long-silence epic test updates
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
