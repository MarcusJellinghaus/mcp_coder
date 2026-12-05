# Summary — #1565 pr_health: split a read-only `assess_pr()` from the label escalation

## Goal

`workflows/pr_health/checks.py` detects PR problems and writes labels in one pass: every
`_check_*` function calls `_escalate`. The hub's PR column (#1574) needs the same verdicts
without label writes. After this change:

- `workflows/pr_health/assess.py` (new, read-only): `PrHealth`, `assess_pr()`, `escalation_target()`.
  It writes nothing, takes no `IssueManager`, and imports neither `update_workflow_label` nor
  `update_issue_labels_in_cache`.
- `workflows/pr_health/checks.py` (escalation): selection, setup, `_escalate`, cache saves and
  `check_pr_health`, now built on `assess_pr(..., first_hit_only=True)`.
- `check_pr_health` keeps its signature, return value, label writes, cache writes, log lines
  (text, level, order) and GitHub calls per poll. No behaviour change for `mcp-coder coordinator`.

## Architectural / design changes

1. **Detection split from escalation.** Each `_check_*` becomes a pure detection step:
   `(health, issue, pr, ...) -> PrHealth`. It returns a copy of `health` with its fields filled
   in (`dataclasses.replace`), or `health` unchanged on a swallowed error. Escalation happens
   only in `checks.py`: `assess_pr` → `escalation_target` → `_escalate`.
2. **One rule table.** `escalation_target(health)` holds the fixed order: merge conflict →
   failing CI → alerts → review feedback. `assess_pr`'s first-hit early return uses the same
   function (`if first_hit_only and escalation_target(health): return health`), so the order
   lives in one place.
3. **Raw values stored, verdicts derived.** `PrHealth` stores what GitHub returned
   (`mergeable_state`, `ci_status`, `ci_conclusion`, alerts, feedback items). The verdicts are
   read-only properties: `merge_conflict`, `ci_failed`, `ci_running`, `untrusted_logins`.
   Stored values and verdicts can't disagree, and today's rules ("dirty"; "completed and not
   success") exist once.
4. **One rule for "unknown" vs "clean".** `None` = not checked, skipped or failed. A checked
   value is always a string: no CI runs → `ci_status == "none"`; a GitHub `mergeable_state` of
   `None` → `"unknown"`. Lists are tuples; empty = checked and clean.
5. **Errors recorded, not just logged.** One helper, `_failed(...)`, does three things for
   every swallowed check error: re-raises rate limits, logs "Failed to … for issue #N: …" at the
   caller's `log_level`, and appends the check name to `PrHealth.lookup_error`.
6. **Untrusted WARNINGs move to `checks.py`.** They carry the repo name, which `assess_pr` does
   not know. `check_pr_health` logs them from `PrHealth` data only when
   `escalation_target(health) is None`, which matches today's output exactly.
7. **Branch status survives.** New `lookup_branch_status()` in `workflow_utils/issue_helpers.py`
   returns the whole `BranchLookup`; `lookup_branch()` is built on it, so the branch rule exists
   once. The vscodeclaude callers of `lookup_branch` don't change.
8. **Full mode for the hub.** `assess_pr(first_hit_only=False)` runs every check (same order,
   same trust gate) and also fills `approved`. The coordinator always passes `True`.

No new packages and no new import edges. tach / import-linter config stays unchanged.

## Final `PrHealth` shape (after step 4)

```python
FeedbackItem = ReviewThreadData | ChangesRequestedData | ConversationCommentData

@dataclass(frozen=True)
class PrHealth:
    issue_number: int
    branch: str | None = None
    branch_status: str | None = None          # "found" / "not_found" / "ambiguous"; None = lookup error
    pr_number: int | None = None
    pr_author: str | None = None              # login for the untrusted-author WARNING
    head_sha: str | None = None
    draft: bool | None = None
    base_branch: str | None = None
    mergeable_state: str | None = None        # "unknown" when GitHub has no answer yet
    ci_status: str | None = None              # "none" = checked, no CI runs
    ci_conclusion: str | None = None
    author_trusted: bool | None = None
    alerts: tuple[AlertData, ...] | None = None
    alerts_final: bool | None = None
    trusted_feedback: bool | None = None
    untrusted_feedback: tuple[FeedbackItem, ...] | None = None
    approved: bool | None = None              # full mode, trusted author, MW3 installed
    lookup_error: tuple[str, ...] = ()        # names of failed checks

    merge_conflict / ci_failed / ci_running / untrusted_logins   # read-only properties
```

`lookup_error` names: `"branch"`, `"pr"`, `"merge_conflict"`, `"ci"`, `"alerts"`,
`"review_comments"`, `"feedback"` (non-empty `PRFeedback.unavailable`).

`PrHealth` is compared with `==` and never hashed; its items need not be hashable.

## Decisions taken in planning

| Topic | Decision |
|---|---|
| Field names | As above. `merge_conflict`, `ci_failed`, `ci_running` and `untrusted_logins` are properties, not fields. |
| `untrusted_feedback` | Stores the items only; the logins come from a property via `dict.fromkeys` (first-seen order, so the WARNING text stays the same). |
| `pr_author` | Added: the untrusted-author WARNING text needs the login. |
| Sentinels | `ci_status="none"` for no CI runs; a `mergeable_state` of `None` → `"unknown"`. |
| `AlertData` | Re-exported from the `mcp_coder.mcp_workspace_github` shim (one line) so `alerts` is typed. |
| `first_hit_only` | Added in step 4 (full mode). Steps 1–3 always stop at the first hit. |
| `approved` typing | `feedback.get("approvals")` + `isinstance(…, list)`; verified with mypy to need no `# type: ignore`. |
| Coordinator CI `lookup_failed` | Recorded in `lookup_error`, no new log line (coordinator output unchanged). |

## Steps

| Step | Commit | Content |
|---|---|---|
| 1 | Split | `assess.py` with step-1 `PrHealth`, `assess_pr`, `escalation_target`; `check_pr_health` loop rewritten; untrusted WARNINGs moved; docstrings fixed; tests moved / rewritten. No behaviour change. |
| 2 | Branch status helper | `lookup_branch_status(..., log_level)`; `lookup_branch` built on it. |
| 3 | Checked-state semantics | `head_sha`, `branch_status`, `lookup_error`, `ci_running`, sentinels, `_failed`, `log_level` on `assess_pr`; docs line. |
| 4 | Full mode | `first_hit_only` parameter, `approved`; `check_pr_health` passes `True`. |

## Files

**Created**
- `src/mcp_coder/workflows/pr_health/assess.py`
- `tests/workflows/pr_health/test_assess.py`
- `tests/workflows/pr_health/test_assess_review_comments.py` (moved from `test_checks_review_comments.py`)
- `tests/workflows/pr_health/test_assess_review_comments_trust.py` (moved from `test_checks_review_comments_trust.py`)
- `tests/workflows/pr_health/test_checks_untrusted_warnings.py`
- `tests/workflows/pr_health/test_assess_full_mode.py` (step 4)

**Modified**
- `src/mcp_coder/workflows/pr_health/checks.py`
- `src/mcp_coder/workflows/pr_health/__init__.py`
- `src/mcp_coder/workflow_utils/issue_helpers.py`
- `src/mcp_coder/mcp_workspace_github.py` (re-export `AlertData`)
- `docs/repository-setup/github.md`
- `docs/hub/data-inventory/pr.md` (`_resolve_pr_target` / `_check_review_comments` → `assess.py`)
- `tests/workflows/pr_health/test_checks.py`
- `tests/workflows/pr_health/test_checks_alerts.py` (logger name)
- `tests/workflows/pr_health/_review_comments_helpers.py` (`ASSESS`, `_assess` helper)
- `tests/workflow_utils/test_issue_helpers.py`

**Removed** (moved, see above)
- `tests/workflows/pr_health/test_checks_review_comments.py`
- `tests/workflows/pr_health/test_checks_review_comments_trust.py`

## Checks for every step

Run `mcp__mcp-tools-py__run_format_code` first, then:
`run_pylint_check`, `run_mypy_check`, `run_ruff_check`, `run_vulture_check`,
`run_tach_check`, `run_lint_imports_check`, `check_file_size` (both modules < 600 lines), and
`run_pytest_check(extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"])`.
All must pass before the step's single commit.
