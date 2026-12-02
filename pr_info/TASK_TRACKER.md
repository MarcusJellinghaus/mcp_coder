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

### Step 1: `ResponseAssembler` passes `cost_usd` through — [step_1.md](./steps/step_1.md)

- [x] Implementation (tests + production code)
- [x] Quality checks (pylint, pytest, mypy, ruff, format) — fix all issues
- [x] Commit message prepared

### Step 2: Usage/cost helpers and guarded token metrics; docs — [step_2.md](./steps/step_2.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest incl. `mlflow_integration`, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

### Step 3: `_mlflow_trace.py` — shape detection, `tool_trace` → messages, pairing — [step_3.md](./steps/step_3.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

### Step 4: `_mlflow_reader.py` — DB, runs, steps, sources; test fixtures — [step_4.md](./steps/step_4.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

### Step 5: `extract_mlflow_tool_calls.py` on the shared reader — [step_5.md](./steps/step_5.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

### Step 6: Permission harvest (`_source_mlflow.py`) on the shared reader — [step_6.md](./steps/step_6.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

### Step 7: `inspect_mlflow_run.py` on the shared reader; tags in the header — [step_7.md](./steps/step_7.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

### Step 8: `search_mlflow_artifacts.py` on the shared reader — [step_8.md](./steps/step_8.md)

- [ ] Implementation (tests + production code)
- [ ] Quality checks (pylint, pytest, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

### Step 9: `get_latest_mlflow_db_entries.py` on the shared reader; README — [step_9.md](./steps/step_9.md)

- [ ] Implementation (tests + production code + README)
- [ ] Quality checks (pylint, pytest, mypy, ruff, format) — fix all issues
- [ ] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared
