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

### Step 1: Durable write and a last-good backup on every write — [step_1.md](./steps/step_1.md)

- [x] Implementation: tests in `test_settings.py` / `test_settings_writer.py`, then `_read_object`, `_write_durable`, `_copy_corrupt`, `_write_file(path, text)` in `settings.py`; `_corrupt` removed; docs §5.1 `hub.json` row
- [x] Quality checks (pytest targeted, mypy, ruff) — fix all issues
- [x] Commit message prepared: `fix(hub): fsync hub.json writes and keep a last-good backup`

### Step 2: Recover from `hub.json.bak` and keep a load-problem record — [step_2.md](./steps/step_2.md)

- [ ] Implementation: tests in `test_settings.py`, then `SettingsLoadProblem`, `SettingsStore.load_problem`, `log_load_problem()`, `.bak` recovery in `_load` (plus #1722 migration-marker handling if merged first); docs §4.12
- [ ] Quality checks (pytest targeted, mypy, ruff) — fix all issues
- [ ] Commit message prepared: `fix(hub): restore hub settings from hub.json.bak and record the reset`

### Step 3: Log the settings notice after the hub's handlers are attached — [step_3.md](./steps/step_3.md)

- [ ] Implementation: tests in `test_engine_log_handlers.py`, then `HubEngine.start()` calls `self._store.log_load_problem()` after attaching handlers (plus `hub-launch.log` prefix filter if #1722 merged first)
- [ ] Quality checks (pytest targeted, mypy, ruff) — fix all issues
- [ ] Commit message prepared: `fix(hub): log the hub settings reset after the log handlers attach`

### Step 4: Show the settings notice in the footer — [step_4.md](./steps/step_4.md)

- [ ] Implementation: tests in `footer/test_basic.py` / `test_publish_footer_only.py`, then `HubSnapshot.settings_problem`, `PublishInputs.settings_problem` + `_envelope`, `HubEngine._publish` wiring, `render_settings_notice` / `SETTINGS_NOTICE` registered after `ENGINE_STATE`; docs §4.11
- [ ] Quality checks (pytest targeted + full unit suite once, mypy, ruff) — fix all issues
- [ ] Commit message prepared: `feat(hub): footer notice when hub settings were restored or reset`

## Pull Request

- [ ] PR review: review the full branch diff against the base branch and address findings
- [ ] PR summary prepared (problem, design changes, decisions, out of scope — see [summary.md](./steps/summary.md))
