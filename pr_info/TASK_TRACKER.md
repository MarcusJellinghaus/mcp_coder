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

### Step 1: Logging doc + links — [step_1.md](./steps/step_1.md)

- [x] Implementation: create `docs/architecture/logging.md`, shorten `docs/cli-reference.md:69` to a link, add the doc to `docs/README.md`
- [x] Quality checks (mypy, ruff, unit pytest) — fix all issues
- [x] Commit message prepared: `docs: add log level strategy (logging.md)`

### Step 2: Per-request check lines and session file line (INFO) — [step_2.md](./steps/step_2.md)

- [x] Implementation (tests + production code): `_run_all_checks` runs requests via `run_request` with one timed INFO line each; `_prompt_in_session` logs the session file at INFO
- [x] Quality checks (mypy, ruff, unit pytest of changed modules) — fix all issues
- [x] Commit message prepared: `feat(rebase): log each check request and session file at INFO`

### Step 3: `run_rebase_workflow` levels and wording — [step_3.md](./steps/step_3.md)

- [x] Implementation (tests + production code): mode-aware `_end`, mode-gated start / check-stage lines, INFO per-commit lines, file names in `Resolving` line, `Force-pushed <branch> (with lease)` success reason
- [x] Quality checks (mypy, ruff, unit pytest of `tests/workflows/rebase/`) — fix all issues
- [x] Commit message prepared: `feat(rebase): mode-aware OUTPUT lines in run_rebase_workflow`

### Step 4: `LlmRebaseStats`, check time, `Conflicts resolved` line — [step_4.md](./steps/step_4.md)

- [x] Implementation (tests + production code): `LlmRebaseStats`, `RebaseRunResult.stats`, stats collection and `Conflicts resolved (<t>)` line in `run_rebase_workflow`
- [x] Quality checks (mypy, ruff, unit pytest of changed modules) — fix all issues
- [x] Commit message prepared: `feat(rebase): collect LLM rebase stats and conflict-loop duration`

### Step 5: `_attempt_rebase_and_push` configurable start line + `branch_unchanged` — [step_5.md](./steps/step_5.md)

- [x] Implementation (tests + production code): keyword-only `start_level` / `start_message`, `RebaseOutcome.branch_unchanged`, `_branch_unchanged` helper
- [x] Quality checks (mypy, ruff, unit pytest of `tests/workflow_steps/`) — fix all issues
- [x] Commit message prepared: `feat(rebase): configurable git-only start line and verified abort flag`

### Step 6: `rebase_with_llm_fallback` numbered stages, stop line, stats on the outcome — [step_6.md](./steps/step_6.md)

- [x] Implementation (tests + production code): `Rebase 1/2` start line, `_stop_line`, `Rebase 2/2` line, `RebaseOutcome.llm_stats` copied on LLM success
- [x] Quality checks (mypy, ruff, unit pytest of changed modules + `tests/workflow_utils/test_phase_lines_shared.py`) — fix all issues
- [x] Commit message prepared: `feat(rebase): numbered rebase stages and git-only stop line`

### Step 7: fix-conflict end lines, plain reasons in the banner, output-line tests — [step_7.md](./steps/step_7.md)

- [ ] Implementation (tests + production code): drop `Rebase result:`, run duration, one `Fix conflict:` end line per non-failing verdict path, `_PLAIN_REASONS` in the banner `Error:`, reworded unknown-state line; rewrite `test_output_lines.py`, adapt `test_core.py`
- [ ] Quality checks (mypy, ruff, unit pytest of changed modules, then full unit suite once) — fix all issues
- [ ] Commit message prepared: `feat(fix-conflict): one end line per verdict path`

## Pull Request

- [ ] PR review: review the full branch diff against the base branch; address findings
- [ ] PR summary prepared: write the PR description (goal, changed OUTPUT lines, new `LlmRebaseStats` / `RebaseOutcome` fields, docs)
