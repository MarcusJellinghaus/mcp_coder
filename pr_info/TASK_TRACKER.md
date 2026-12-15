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

### Step 1: Contract fixed sections, mapping header, README row — [step_1.md](./steps/step_1.md)

- [x] Implementation (documentation only: `docs/hub/watch-contract.md` sections 1–7, `docs/hub/watch-test-mapping.md` header, `docs/hub/README.md` row)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Scenarios and mapping — single issue, all builds, `--since`, CLI, helpers — [step_2.md](./steps/step_2.md)

- [x] Implementation (documentation only: scenario sections `Start and exit`, `Single issue`, `All builds and --since`; mapping sections for 9 test files)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Scenarios and mapping — list and epic mode; completeness check — [step_3.md](./steps/step_3.md)

- [x] Implementation (documentation only: scenario sections `List` and `Epic`; mapping sections for 8 test files; completeness check passes)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
