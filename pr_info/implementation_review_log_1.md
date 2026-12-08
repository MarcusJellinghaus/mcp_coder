# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

`src/mcp_coder/hub/core/actions/merge.py:191` — medium — If the PR merges but the final label write fails (`finish_merge_outcome` returns rc=1 with `update_issue_labels=True`), the code drops rc at line 163 and still returns `ok=True` with "merged PR #N". The status bar shows messages only for `ok=False`, so the user never learns the issue was left at `status-10` / `status-99f` on GitHub. Fix: when `update_issue_labels` is on and `written` is False, return a message such as "merged PR #N — label update failed", or return `ok=False`.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/actions/merge.py (around lines 163-191), stop discarding the rc from finish_merge_outcome. When update_issue_labels is enabled and the final label write fails (rc=1 / written is False), return ok=False with a message such as "merged PR #N — label update failed" so the status bar shows it. Add a unit test where the merge succeeds but the label write fails, and assert that the failure reaches the user.

**Changes**:

applied
applied
