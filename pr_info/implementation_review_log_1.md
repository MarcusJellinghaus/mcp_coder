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

## Round 2 — 2026-12-11

**Findings**:

`src/mcp_coder/hub/core/sources/pr_health.py:494` — low — `get_closing_issue_numbers` catches errors itself and returns `[]` (`_handle_github_errors(default_return=[])`); only rate-limit, 401 and 403 errors get past it. So a temporary GraphQL failure is stored in the memo as "no closing references" for that `updated_at`, and the `for #N` hint from closing references is lost until the PR changes. The `except` branch here, which keeps the previous `closing` and resets `updated_at` so the call is retried, only handles errors that are raised, so it never runs for these cases.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/sources/pr_health.py around line 494, stop caching a GraphQL failure as "no closing references". `get_closing_issue_numbers` swallows errors and returns [] via `_handle_github_errors(default_return=[])`, so the existing except branch never runs for these cases. Make the failure visible to the caller, for example by calling a variant or helper that raises instead of returning the default, or by having it return None on error. On failure, keep the previous `closing` value and leave `updated_at` unset so the call is retried on the next refresh. Add a unit test where the closing-references lookup fails temporarily: the memo must not store [] for that `updated_at`, and the next refresh must retry and recover the `for #N` hint.

**Changes**:

applied
applied

## Round 3 — 2026-12-11

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
