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

### Step 1: `IgnoreLabel`, accessors, `epic` validation, `Epic` label (TDD)

[Details](./steps/step_1.md)

- [x] Implementation: tests first, then `IgnoreLabel`, `get_ignore_label_specs()`, `ignore_labels_by_name()`, `get_epic_label_names()`, `epic` validation in `label_config.py`; `Epic` entry and `"epic": true` on `Overview` in `labels.json`
- [x] Quality checks — fix all issues (format, pylint, mypy, pytest, lint-imports, tach, vulture)
- [x] Commit message prepared

### Step 2: Help text and docs name `Epic`

[Details](./steps/step_2.md)

- [x] Implementation: `gh_parsers.py` epilog, `labels_schema.md`, `label-setup.md`, `cli-reference.md`, `github.md`, `jenkins_status_check.md`, `epic_run/SKILL.md`
- [x] Quality checks — fix all issues (format, pylint, mypy, pytest)
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
