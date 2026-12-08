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

## Round 2 — 2026-12-08

**Findings**:

`src/mcp_coder/hub/core/actions/merge.py:198` — low — The label can be written while no cache patch is made. This happens when the snapshot's issue labels contain neither `status-10` nor `status-99f`: `old` is then None and `from_label_id` falls back to `row.status`. `finish_merge_outcome` still writes the label on GitHub, but the code returns `ok=True` with no cache patch, no replacement `IssueData` and no `refreshed_at`. That breaks R-72 and F2's rule that every hub label write sets `refreshed_at`. Fix: refuse the merge with "nothing to merge" when `old` is None, or still set `memory`/`issues` after a successful write.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/actions/merge.py (around line 198), handle a successful label write when `old` is None. This happens when the snapshot's issue labels contain neither status-10 nor status-99f. In that case, still build the replacement IssueData and the memory/issues cache patch, and set refreshed_at, just as the normal path does, so every hub label write patches the cache (R-72/F2). Add a unit test where the snapshot labels lack the status label, the write succeeds, and the cache patch with refreshed_at is still returned.

**Changes**:

applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
