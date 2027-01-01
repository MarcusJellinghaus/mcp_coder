# #2041: split the work collection, share the label logic, drop dead code

## Goal

Cleanup of the coordinator. **One intended behaviour change:** a repo whose cached
issue read (or first filter) fails is skipped, instead of fetched directly.

## Architecture / design changes

| Area | Before | After |
|---|---|---|
| First workflow label | `core._workflow_label`, `launch_bot_records._label_pair` | `first_workflow_label` in `config/workflow_mapping.py` |
| Label swap on issue data | four places, two behaviours | `swap_label` in `workflow_utils/issue_helpers.py` (remove, then append once) |
| Dispatch record | hub derives the labels again | `DispatchRecord.old_label` / `new_label` (intended swap; `result` says whether it was written) |
| Config narrowing | `assert` blocks in `cycle` and `dry_run` | `validate_repo_config` returns `dict[str, str]` |
| Issue read failure | direct fetch fallback | repo skipped with a WARNING, exit code 0 |
| `cache_refresh_minutes` | read per repo, inside the fallback `try` | read once before the repo loop; a wrong type ends the run |
| `_collect_work` | one function | `_collect_work` → `_collect_repo` → `_check_capacity`, `_read_issues` |

Simplifications chosen (KISS):

- `validate_repo_config` is the shared config helper; no second function.
- The checks after the read (labels, park selection, PR health, alerts) stay
  inline in `_collect_repo`.
- `_apply_escalations`, `_label_pair`, `_swap` and `LabelPair` are deleted, not
  wrapped.

## Constraints for every step

- `.claude/knowledge_base/refactoring_principles.md` applies to moved code.
- `cycle.py` stays under 750 lines (712 at the start); new docstrings are short.
- No test file may pass 750 lines (`tests/hub/core/actions/test_merge.py` is at 749:
  add nothing there).
- New cycle helpers stay in `cycle.py` (tests patch names there; the hub's
  warn-once filter is bound to that logger).
- `find_references` misses string patch targets in tests: search them as text.
- `load_repo_config` and `validate_repo_config` stay public.
- `issue_conversation` stays a separate read. `NOT_STARTED` still moves the cached
  label. One Jenkins request per job. An invalid repo config ends the whole run.

## Steps

1. `first_workflow_label`
2. `swap_label`
3. Labels on `DispatchRecord`, hub cleanup
4. Drop `dispatch_workflow`'s `workflow_name`
5. `check_pr_health` takes `repo_url`
6. `validate_repo_config` returns the config
7. Remove the direct-fetch fallback
8. Split `_collect_work`
9. Docs and "Step N" comments

## Files

No files or folders are created outside `pr_info/`. Modified:

**Source** (`src/mcp_coder/`)

- `config/workflow_mapping.py`
- `workflow_utils/issue_helpers.py`
- `utils/repo_config.py`
- `workflows/coordinator/`: `__init__.py`, `core.py`, `cycle.py`, `park.py`, `dry_run.py`
- `workflows/pr_health/checks.py`
- `cli/commands/coordinator/commands.py`
- `hub/core/warn_once.py`
- `hub/core/actions/`: `hand_to_bot.py`, `merge.py`
- `hub/core/cycles/`: `launch_bot.py`, `launch_bot_records.py`

**Other**

- `vulture_whitelist.py`
- `docs/coordinator-vscodeclaude.md`, `docs/configuration/config.md`

**Tests** (`tests/`)

- `config/test_workflow_mapping.py`, `workflow_utils/test_issue_helpers.py`, `utils/test_repo_config.py`
- `workflows/coordinator/`: `test_core_dispatch.py`, `test_core_eligibility.py`, `test_cycle.py`, `test_cycle_lock.py`, `test_cycle_park.py`, `test_park.py`
- `workflows/pr_health/test_checks*.py`
- `cli/commands/coordinator/`: `test_commands.py`, `test_commands_capacity_gate.py`, `test_commands_dispatch_lock.py`, `test_commands_dispatch_order.py`, `test_commands_output_lines.py`, `test_commands_pr_health.py`, `test_commands_trust_gate.py`, `test_integration.py`
- `hub/core/cycles/test_launch_bot_records.py`, `hub/core/actions/test_hand_to_bot.py`

## Notes

- `check_pr_health`: "pass it by keyword" is read as keyword-only `repo_url` after
  the issue list.
- #1587 (open) also edits `docs/coordinator-vscodeclaude.md`,
  `vulture_whitelist.py` and the coordinator tests' `conftest.py`; whichever merges
  second rebases.
