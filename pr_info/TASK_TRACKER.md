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

### Step 1: Contract and docs — [step_1.md](./steps/step_1.md)

- [x] Implementation (update `watch-contract.md`, `cli-reference.md`, `open-decisions.md` D-31, `watch-test-mapping.md`; docs only)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 2: Epic mode survives Jenkins outages — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code: `LISTING_FRESH`, `jenkins-down` / `jenkins-back`, quiet line before start, freshness rule)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 3: Run folder and CLI flags — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code: `run_state.run_dir`, epic flag rejections, run folder created and passed as `log_dir`)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 4: `run.toml` reader — [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code: `RunConfig`, `Handoff`, `parse_entry`, `parse_run_config`, `RunConfigReader`)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 5: Run set and outside blockers (`epic_run.py`) — [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code: `body_children`, `Outside`, `RunSet`, `run_set`; `epic.candidates` takes `issues` + `links`)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 6: Decisions and `status.md` rows (`epic_run.py`) — [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code: `Decision`, `StatusRow`, `Plan`, `plan`, `status_markdown`; `epic._merged` → `is_merged`)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 7: `EpicWatch` wiring: run set, scope, `run.toml`, done rule — [step_7.md](./steps/step_7.md)

- [x] Implementation (tests + production code: `RunConfigReader` and `run_set` wired in, `--issues` / `--since` / `--watch-only` paths removed, done rule on unheld members, existing epic scenarios and contract WC rows updated)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 8: `EpicWatch` wiring: decision events, dedupe, `status.md` — [step_8.md](./steps/step_8.md)

- [x] Implementation (tests + production code: `write_status`, `_before_start` hook, `_decision_events` with dedupe, `status.md` writing, existing epic scenarios and contract WC rows updated)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

### Step 9: `/epic_run` skill — [step_9.md](./steps/step_9.md)

- [x] Implementation (rewrite epic mode in `SKILL.md`; move list-mode rules to `watch_list_mode.md`; skill text only)
- [x] Quality checks — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared (summary of changes, design decisions, contract rows added)
