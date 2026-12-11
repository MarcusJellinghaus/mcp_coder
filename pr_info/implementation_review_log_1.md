# review-implementation review log 1

## Round 1 — 2026-12-11

**Findings**:

`src/mcp_coder/hub/core/sources/pr_health.py:556` — low — When the PR list can't be fetched, `_previous_rows` returns the remembered PR rows as they were: their old `selected_by` stays and the in-issue-row check and current mode are not applied again. While the fetch keeps failing, a PR an issue row now holds can show in both rows, and after a switch to None a PR picked only by the old mode keeps its row.

`src/mcp_coder/hub/core/pr_rows.py:90` — low — `_attention` copies the untrusted-author and untrusted-feedback reason texts and rule from `assess/attention.py:81-88` instead of sharing them, so the two sets of texts can drift apart.

`src/mcp_coder/hub/core/pr_rows.py:63` — low — `pr_next_action` shows "waiting for @None" when the PR has no author (`pr["user"]` is None, e.g. a deleted GitHub account).

**Decisions**:

tasks

- In src/mcp_coder/hub/core/sources/pr_health.py around line 556 (`_previous_rows` fallback when the PR list fetch fails), apply the current selection mode and the in-issue-row check to the remembered PR rows again. Drop rows whose PR an issue row now holds, and drop rows no longer selected under the current mode (e.g. after a switch to None). Add a unit test for both cases while the fetch fails.
- In src/mcp_coder/hub/core/pr_rows.py around line 90, stop copying the untrusted-author and untrusted-feedback reason texts and rule in `_attention`. Share them with assess/attention.py:81-88, either by importing shared constants or a helper or by moving them into one shared place, so both sites use the same definitions. Make sure the existing tests still pass.
- In src/mcp_coder/hub/core/pr_rows.py around line 63, handle a PR with no author (`pr["user"]` is None, e.g. a deleted account) in `pr_next_action` so it never renders "waiting for @None". Use a fallback such as "waiting for author" and add a unit test for the None-user case.

**Changes**:

applied
applied
applied
applied
