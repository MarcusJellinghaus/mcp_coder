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

### Step 1: Restructure `docs/CONTRIBUTING.md` — [step_1.md](./steps/step_1.md)

- [x] Implementation: add `## How to contribute` section, move existing intro and links under `## Developing MCP Coder`, fold trailing security line into the bug-reports bullet; verify links resolve
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Add `## Contributing` to `README.md` — [step_2.md](./steps/step_2.md)

- [ ] Implementation: add `## Contributing` section before `## Security and license`, keep existing Documentation bullet; verify links resolve
- [ ] Quality checks — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the issue's acceptance criteria
- [ ] PR summary prepared
