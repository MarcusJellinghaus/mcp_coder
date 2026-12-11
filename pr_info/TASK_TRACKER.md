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

### Step 1: Run fakes via one fake requester; count only per-PR CI calls

See [step_1.md](./steps/step_1.md).

- [ ] Implementation: rewrite run fakes in `tests/workflows/pr_health/test_checks_warm_cache.py` (`_run_payload`, `_RUNS`, `_fake_requester`, `PaginatedList` side effect), count only `head_sha=` calls, rename test, fix docstrings; run and delete the `.scratch/test_probe_1743.py` probe
- [ ] Quality checks (targeted pytest, full unit suite, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
