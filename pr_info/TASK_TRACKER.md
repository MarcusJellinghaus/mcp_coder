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

### Step 1: Move the text path to `_text.py`
See [step_1.md](./steps/step_1.md)

- [x] Implementation: repoint text-mode test patches to `._text`, delete dead agent-path `store_langchain_history` patches, move `_ask_text` / `_ask_text_stream` to `_text.py`, update `__init__` imports, `.importlinter`, `_errors_404.py` docstring; move-check probe sets identical
- [x] Quality checks (format, pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 2: Move the agent path to `_agent_mode.py`
See [step_2.md](./steps/step_2.md)

- [x] Implementation: repoint agent-mode test patches to `._agent_mode`, update live store guard and `TestImportCycle`, move `_AGENT_OVERALL_TIMEOUT`, `_ask_agent`, `_INTERNAL_DONE_KEYS`, `_strip_internal_done_keys`, `_ask_agent_stream` to `_agent_mode.py`, update `__init__` imports, `.importlinter`, docstrings (`_config_diagnostics.py`, `_messages.py`, `_usage.py`); move-check probe sets identical
- [x] Quality checks (format, pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 3: Move the entry points to `_entry.py`; reduce `__init__` to the public API
See [step_3.md](./steps/step_3.md)

- [x] Implementation: repoint entry patches to `._entry` and `_LC_CONFIG` to `._config_source`, move test private-name imports to defining modules, move `_resolve_session_id`, `ask_langchain`, `ask_langchain_stream` to `_entry.py`, reduce `__init__` to import + `__all__`, update `verify_sections.py`, `.importlinter`, `_setup.py` docstring; move-check probe sets identical
- [x] Quality checks (format, pylint, pytest, mypy, ruff, lint-imports, tach, vulture, file size) — fix all issues
- [x] Commit message prepared

### Step 4: Merge the duplicated backend check into `_require_backend`
See [step_4.md](./steps/step_4.md)

- [x] Implementation: add test `test_stream_raises_on_first_next_when_backend_not_configured`, add `_require_backend` to `_entry.py` and use it in both entry points
- [x] Quality checks (format, pylint, pytest, mypy, ruff, lint-imports, vulture, file size) — fix all issues
- [x] Commit message prepared

## Pull Request

- [ ] PR review: review the full branch diff against the base branch
- [ ] PR summary prepared
