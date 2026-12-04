# Summary — coordinator: dispatch PR-health escalations (status-71/81) in the same run (#1553)

Follow-up to #1465 (epic #1188). Reverses #1465's "Same-run dispatch is not required".

## Problem

In `_collect_work` (`src/mcp_coder/cli/commands/coordinator/commands.py`) the eligible list is
filtered from the cached issues **before** `check_pr_health` runs. PR-health escalates a
`status-10:pr-created` issue to `status-71` / `status-81` on GitHub and in the on-disk issue cache,
but not in memory, so dispatch only picks it up on the next coordinator run (≈1 min later).

## Goal

Keep the two steps (escalate, then dispatch), but in **one coordinator call**: `status-71`
(fix-conflict) and `status-81` (fix-ci) escalations are dispatched in the run that detected them.

## Architectural / design changes

1. **`check_pr_health` reports its escalations.**
   Return type `None` → `dict[int, str]` (issue number → new label name). It contains only
   escalations whose `update_workflow_label` succeeded. Early returns (no `status-10` issues,
   setup failure) return `{}`. `GitHubRateLimitError` still propagates (mapping lost, next run
   reads 71/81 from the cache — unchanged behaviour).

2. **Collection via a keyword-only accumulator.**
   Only `_escalate` knows whether the label update succeeded. A `escalated: dict[int, str]`
   keyword-only parameter **without default** is threaded through `_escalate` and the four
   `_check_*` helpers (a forgotten argument fails mypy instead of silently dropping escalations).
   `_escalate` records the entry exactly where it writes the issue cache. The `_check_*` helpers
   keep returning `True` on "attempted" (the one-action-per-issue check chain depends on it).

3. **`PR_CREATED_LABEL` is public API of `workflows.pr_health`** (exported from `__init__.py`)
   so the coordinator can do the in-memory label swap with the same constant.

4. **In-memory swap + re-filter in `_collect_work`.**
   The fetch `try` (fetch + first `_filter_eligible_issues`) and the direct-fetch fallback are
   unchanged. In the `else:` branch, when `check_pr_health` returned a non-empty mapping:
   - a new private helper `_apply_escalations(all_issues, escalated)` returns a new list in the
     same order, where each escalated issue is a `copy.copy` with a **new** `labels` list:
     `status-10:pr-created` removed, target appended if missing — exactly what
     `update_issue_labels_in_cache(old=status-10, new=target)` does on disk;
   - `eligible_issues = _filter_eligible_issues(<that list>)` **replaces** the first result
     (never append: the original dict of a `status-10` + `status-08` issue must not survive).
   This happens before the `Found N eligible issues` log, so work items, the global sort
   (`stage_index`, 81 → 71 first), the trust gate and dispatch all see the copies. Dispatch's
   cache write-back uses the in-memory label as `old_label` → `status-71` / `status-81`.

Swap only, never clear other workflow labels in memory (memory and `.issues.json` stay identical;
a `status-10` + `status-08` issue escalated to 71/81 carries two bot_pickup labels and stays
ineligible until the next refresh). No extra GitHub calls; one extra `_filter_eligible_issues`
call only when PR-health escalated something.

## Files

### Modified
| File | Change |
|---|---|
| `src/mcp_coder/workflows/pr_health/checks.py` | accumulator in `_escalate` / `_check_*`; `check_pr_health` returns `dict[int, str]` |
| `src/mcp_coder/workflows/pr_health/__init__.py` | export `PR_CREATED_LABEL` |
| `src/mcp_coder/cli/commands/coordinator/commands.py` | `_apply_escalations` helper; re-filter in `_collect_work`; docstring |
| `tests/workflows/pr_health/test_checks.py` | direct `_check_ci` / `_check_merge_conflict` calls pass `escalated={}` |
| `tests/workflows/pr_health/test_checks_review_comments.py` | direct `_check_review_comments` call passes `escalated={}` |
| `tests/workflows/pr_health/test_checks_review_comments_trust.py` | direct `_check_review_comments` call passes `escalated={}` |
| `tests/cli/commands/coordinator/conftest.py` | `_no_pr_health` → `return_value={}` |
| `tests/cli/commands/coordinator/test_commands_pr_health.py` | expose cache-update mock in `_Env`; 3 new tests |
| `docs/repository-setup/jenkins.md` | one sentence in "PR-health inside the gate" |
| `docs/coordinator-vscodeclaude.md` | "in the same run" in the PR-health list |

### Created
| File | Purpose |
|---|---|
| `tests/workflows/pr_health/test_checks_escalations.py` | return-value tests of `check_pr_health` |

## Steps

1. `step_1.md` — `check_pr_health` returns its successful escalations (pr_health package + tests).
2. `step_2.md` — `_collect_work` applies the escalations in memory and re-filters; coordinator
   tests; docs.
