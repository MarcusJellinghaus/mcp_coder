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

### Step 1: `promotes_to` replaces `promotable` (generated output unchanged)

See [step_1.md](./steps/step_1.md)

- [ ] Implementation (tests + production code): `get_promotions()`, `_validate_promotions()`, `labels.json` / `labels_schema.md` fields, `build_promotions()` 3-tuples, docs + help text wording
- [ ] Quality checks — fix all issues (format, pylint, mypy, fast pytest; `approve-command.yml` byte-identical)
- [ ] Commit message prepared

### Step 2: `status-01b:analysed-awaiting-blocker` label (no approval fields yet)

See [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code): label in `labels.json`, workflow-matrix card, count / eligibility / stale-session tests
- [ ] Quality checks — fix all issues (format, pylint, mypy, fast pytest; `approve-command.yml` byte-identical)
- [ ] Commit message prepared

### Step 3: `/approve` Action with the blocked target; approval fields on 01 / 01b; regenerate once

See [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code): plain-JS `_APPROVE_SCRIPT`, approval fields on 01 / 01b, regenerate workflow + doc snippets via scratch probe (probe deleted)
- [ ] Quality checks — fix all issues (format, pylint, mypy, fast pytest; `TestGeneratedWorkflowsConsistency` passes, LF endings)
- [ ] Commit message prepared

### Step 4: `/issue_approve` parks natively blocked issues; skill-table test; supervisor note

See [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests + production code): `test_issue_approve_skill_table.py`, `issue_approve/SKILL.md` table + rules + report, `issue_analyse_supervisor/SKILL.md` note
- [ ] Quality checks — fix all issues (format, pylint, mypy, fast pytest)
- [ ] Commit message prepared

### Step 5: Process docs, `epic_run` skill, D-09 comment text

See [step_5.md](./steps/step_5.md)

- [ ] Implementation (tests + production code): `01-issue-discussion.md`, `claude_cheat_sheet.md`, `development-process.md`, `epic_run/SKILL.md`, `open-decisions.md` D-09
- [ ] Quality checks — fix all issues (format, pylint, mypy, fast pytest incl. doc tests)
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the summary and all steps
- [ ] PR summary prepared
