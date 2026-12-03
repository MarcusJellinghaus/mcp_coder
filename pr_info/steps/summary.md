# Summary: Skip issues with open native blockers, like the `blocked` label (#1527)

## Goal

mcp-coder skips an issue only when it carries an ignore label (`blocked`, `wait`, `Overview`).
GitHub's native "blocked by" links are invisible to it. After this change, an issue with an
**open native blocker** is treated like an issue with an ignore label at every place ignore
labels are checked. The one exception is in vscodeclaude: an existing session for such an issue
is kept, not deleted.

Source of the blocker information: `IssueData["blocked_by_open"]` from mcp-workspace (the number
of open native blockers; `NotRequired[int | None]`). A missing key, `None` or `0` means "not
blocked". Always read it with `.get()`, never `issue["blocked_by_open"]`.

## Prerequisite

The environment needs mcp-workspace at or after `2c735f5` (MarcusJellinghaus/mcp-workspace#431),
whose `IssueData` declares `blocked_by_open`. Step 1's first test checks this. If it fails, the
implementer writes one line to `pr_info/.blocked.txt` and stops.

## Architectural / design changes

1. **One shared rule in `workflow_utils/issue_helpers.py`** (below `cli` and `workflows` in
   `.importlinter`):
   - `BLOCKED_BY_DEPENDENCY = "blocked by dependency"`: the one reason string, used everywhere
     (helpers, vscodeclaude HOLD reason, stats count).
   - `has_open_blocker(issue) -> bool`
   - `ignore_reason(issue, ignore_labels) -> str | None`: the matching label (as written on the
     issue) first, else `BLOCKED_BY_DEPENDENCY`, else `None`. It lower-cases the configured names
     itself, so it accepts `list[str]` and lower-cased sets alike.
   All mcp_coder sites switch their label check to `ignore_reason(...) is not None`.

2. **Coordinator, issue stats, PR health, vscodeclaude new sessions / restart loop**: each one-line
   label check is replaced by `ignore_reason`. Issue stats extends its existing INFO line with a
   native-only count (`K blocked by dependency`), and prints it also when the ignore-label list is
   empty but native blockers were filtered.

3. **vscodeclaude assessment** (detect → assess → decide pipeline):
   - `IssueFacts` and `IssueState` get two new fields with defaults: `blocked_label: str | None`
     (the matching ignore label) and `dependency_blocked: bool` (open native blocker). Both can
     be true at once.
   - `is_blocked` stays label-only and keeps feeding `is_eligible`. The native flag does **not**
     enter `is_eligible`, nor `_issue_facts`' short-circuits guarding `is_unassigned` / `is_stale`.
     So natively blocked sessions that are stale, closed, unassigned or label-blocked are still
     deleted.
   - The DELETE reason for a label-blocked issue becomes `blocked (label: <name>)`.
   - New `SessionAction.HOLD`. In `decide()`, **after** the guard, a RESTART for a natively
     blocked issue becomes `HOLD` with reason `blocked by dependency`. Every other decision,
     including the guard's SKIP, is unchanged.
   - HOLD displays as `Blocked (dependency)` (`ACTION_DISPLAY`), is excluded from cleanup next to
     RESTART (no warning), and is never restarted. HOLD sessions are inactive and not restarted,
     so they don't count toward the session limit (no code change needed there). When the
     blocker closes, HOLD turns back into RESTART on the next run.
   - The audit and `--explain` show both new fields (`SessionAssessment._flatten`).

4. **Jenkins watcher (`tools/`)**: no mcp_coder helper import (it runs on the tool env's
   mcp-coder and is copied verbatim to mcp-workspace). `IssueRead` gets a trailing
   `dependency_blocked: bool = False`, filled in `read_issues` with
   `(raw.get("blocked_by_open") or 0) > 0`. A new helper `ignored_names(labels, read)` returns the
   ignore labels plus the pseudo-name `"blocked by dependency"`. `check_labels` calls it in place
   of `ignore_labels(labels, read.names) if read else []`, so every path keyed on `ignored`
   (early returns, `decide()`'s `your-turn`, `next_commands`, PR verdicts) follows unchanged and
   `jenkins_watch.py` does not grow.

5. **Tests**: one shared parametrize table `BLOCKER_CASES` in `tests/github_factories.py` (label
   only, native only, both, neither, field missing, `None`, `0`) is reused at every mcp_coder
   site. Each site test keeps only its own expectation.

## KISS choices

- One reason constant instead of repeated literals; the stats count compares against it, which
  keeps the count native-only because the label wins in `ignore_reason`.
- HOLD swap is four inline lines in `decide()`; `_decide_unguarded` is untouched.
- The call sites keep their existing lower-cased label sets (accepted by `ignore_reason`).
- The watcher helper also handles `read is None`, so `check_labels` changes one line.
- `status.get_next_action` (legacy, unused by the status table) is left alone.

## Files

### Modified (source)
- `src/mcp_coder/workflow_utils/issue_helpers.py` (step 1)
- `src/mcp_coder/cli/commands/coordinator/core.py` (step 2)
- `src/mcp_coder/cli/commands/coordinator/issue_stats.py` (step 3)
- `src/mcp_coder/workflows/pr_health/checks.py` (step 4)
- `src/mcp_coder/workflows/vscodeclaude/issues.py` (step 5)
- `src/mcp_coder/workflows/vscodeclaude/session_restart.py` (step 5)
- `src/mcp_coder/workflows/vscodeclaude/assessment.py` (steps 6, 7)
- `src/mcp_coder/workflows/vscodeclaude/types.py` (steps 6, 7)
- `src/mcp_coder/workflows/vscodeclaude/status.py` (step 7)
- `src/mcp_coder/workflows/vscodeclaude/cleanup.py` (step 7)
- `src/mcp_coder/workflows/vscodeclaude/__init__.py` (step 9, docstring matrix only)
- `tools/jenkins_watch_labels.py` (step 8)
- `tools/jenkins_watch.py` (step 8, one call site + import + docstring wording)

### Modified (tests)
- `tests/github_factories.py` (step 1: `BLOCKER_CASES`)
- `tests/workflow_utils/test_issue_helpers.py` (step 1)
- `tests/cli/commands/coordinator/test_core_eligibility.py` (step 2)
- `tests/cli/commands/coordinator/test_issue_stats.py`, `test_issue_stats_cli.py` (step 3)
- `tests/workflows/pr_health/test_checks_selection.py` (step 4)
- `tests/workflows/vscodeclaude/test_issues_eligibility.py`,
  `test_session_restart_issue_status.py` (step 5)
- `tests/workflows/vscodeclaude/conftest.py`, `test_assessment_issue_facts.py`,
  `test_assessment_layers.py` (step 6)
- `tests/workflows/vscodeclaude/test_status_display.py`, `test_cleanup_get_stale_sessions.py`,
  `test_cleanup.py`, `test_session_restart_issue_status.py` (step 7)
- `tests/tools/test_jenkins_watch_labels.py`, `test_jenkins_watch_labels_github.py`,
  `test_jenkins_watch_github.py` (step 8)

### Created (tests)
- `tests/workflows/vscodeclaude/test_assessment_hold.py` (step 7)

### Modified (docs, step 9)
- `docs/getting-started/label-setup.md`
- `docs/coordinator-vscodeclaude.md`
- `src/mcp_coder/config/labels_schema.md`
- `tools/jenkins_status_check.md`
- `.claude/CLAUDE.md`
- `docs/repository-setup/claude-permissions/tool-inventory.md`

## Steps (one commit each)

| Step | Content |
|------|---------|
| 1 | Shared helpers + `BLOCKER_CASES` + environment check |
| 2 | Coordinator eligibility (`_filter_eligible_issues`, fallback `get_eligible_issues`) |
| 3 | Issue stats filter and INFO line |
| 4 | PR-health selection |
| 5 | vscodeclaude: no new session, no restart for natively blocked issues |
| 6 | vscodeclaude assessment: `blocked_label` / `dependency_blocked` fields, label reason, audit |
| 7 | vscodeclaude `SessionAction.HOLD` (decide, display, cleanup) |
| 8 | Jenkins watcher |
| 9 | Docs |

## Out of scope

- Retiring the `blocked` label or the `**Blocked by**` first-line convention.
- Re-checking blockers after dispatch (`create_pr`, `fix_ci`, `fix_conflict`).
- After merge (not part of this PR): re-sync mcp-workspace's verbatim copy of `tools/jenkins_watch*`.
