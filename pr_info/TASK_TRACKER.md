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

### Step 1: `trusted_commenters` login form in the config template and `config.md`
See [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code): template comment line + placeholder rename in `user_config.py` and `config.md` template block; key table row; `[github]` TOML example
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

### Step 2: `dependabot[bot]` login form in `docs/repository-setup/github.md`
See [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code): "Bots and machine authors" bullet uses `` `dependabot[bot]` ``
- [x] Quality checks (pylint, pytest, mypy) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review all changes against `pr_info/steps/summary.md`
- [ ] PR summary prepared
