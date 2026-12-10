# review-implementation review log 1

## Round 1 — 2026-12-10

**Findings**:

Wrote no files. The three changed test modules pass (109 tests).

docs/hub/data-inventory/status-label.md:26 — low — The `bots_follow_up` row still calls the flag a "candidate for F3's PR-range selection". The PR range no longer selects issues; it only gates the why-line and the held rule. Reword it the way the `pr_range` row at line 39 was reworded.
tests/hub/core/assess/test_attention.py:291 — medium — Acceptance asks for tests showing the "other PR rules unchanged outside the PR range / status-10", but only the held rule and the review RED rule (`is_10 and review`) are covered at status-07, both in the held `(S07, BLOCKED)` case. Missing cases:
  - a non-held status-07 row with a merge conflict or failing CI, to show the YELLOW "coordinator escalates it automatically" rule does not fire;
  - a status-07 row with `branch_status="not_found"` or `"ambiguous"`, to show the DARK_RED "status-10 but branch …" rule does not fire;
  - a held row with no status label and problems, to show the held rule's `in_pr_range` gate returns false when there is no status.

**Decisions**:

tasks

- In docs/hub/data-inventory/status-label.md:26, reword the `bots_follow_up` row so it no longer calls the flag a "candidate for F3's PR-range selection". Use the same wording as the `pr_range` row at line 39: the PR range now only gates the branch why-line and the held rule, and no longer selects which issues get assessed.
- In tests/hub/core/assess/test_attention.py, near line 291, add three tests showing the other PR rules stay unchanged outside the PR range / status-10: (1) a non-held status-07 row with a merge conflict or failing CI, asserting that the YELLOW "coordinator escalates it automatically" rule does not fire; (2) a status-07 row with branch_status="not_found", and another with "ambiguous", asserting that the DARK_RED "status-10 but branch …" rule does not fire; (3) a held row with no status label and PR problems, asserting that the held rule does not fire because its in_pr_range gate returns false when there is no status.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-10

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
