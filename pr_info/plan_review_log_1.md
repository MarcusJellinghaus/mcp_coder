# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

`pr_info/steps/step_2.md:55` — medium — The plan says `_fetch_missing_issue` "writes `{number: issue}` into `run.cached_issues_by_repo[repo]`". Today's code does something different: it replaces the whole repo entry with every fetched issue (`{i["number"]: i for i in fetched}`), and it does so even when the issue is not among them. `cycle.py` depends on this: its comment reads "restart replaces top-level entries", and its launch phase reads the whole entry. This step is meant as a pure restructure, so it should name the replace-with-all-fetched behaviour and the write-back on not-found.

`pr_info/steps/step_1.md:37` — medium — The fetched-and-found test only checks `cached["owner/repo"][101]`. That does not pin the write-back that step 2 must keep. The test should have `get_all_cached_issues` return a second issue (e.g. #102) and assert that the repo entry holds both. The not-found test should assert the write-back as well.

`pr_info/steps/step_3.md:102` — medium — The assertion "every loaded branch cache's `save` is called once" does not fit `patch_branch_cache`. That helper returns one shared mock cache from every `load`. In the `branch_prep` and `file_rewrite` rows both repos load that same mock, so `save` runs twice on it and the assertion fails. In the `branch_cache` row the second `load` raises. Either give each repo its own mock cache, or assert that the `save` count equals the number of successful loads.

`pr_info/steps/step_3.md:106` — low — There is a test for the PID-store failure but none for the reload path, where the reload returns `None` or raises. That path is what covers the ignored `False` from `update_session_status`. Both lead to `window opened, session not saved` (`pr_info/steps/summary.md:68`, `pr_info/steps/step_3.md:41`).

**Decisions**:

tasks

- In pr_info/steps/step_2.md:55, correct the description of `_fetch_missing_issue`: it replaces the whole `run.cached_issues_by_repo[repo]` entry with all fetched issues (`{i["number"]: i for i in fetched}`), and does this even when the requested issue is not among them. State that the restructure must keep both the replace-with-all-fetched behaviour and the write-back on not-found, because cycle.py's launch phase reads the whole entry.
- In pr_info/steps/step_1.md:37, extend the fetched-and-found test so `get_all_cached_issues` returns a second issue (e.g. #102), and assert that `cached["owner/repo"]` holds both #101 and #102. In the not-found test, assert that the fetched issues are still written back to the repo entry.
- In pr_info/steps/step_3.md:102, fix the branch-cache `save` assertion so it works with `patch_branch_cache`. Either give each repo its own mock cache, or assert that the `save` call count equals the number of successful loads: 2 in the `branch_prep` and `file_rewrite` rows, 1 in the `branch_cache` row, where the second load raises.
- In pr_info/steps/step_3.md (near line 106), add test cases for the session reload path where the reload returns `None` and where it raises. Both must end in the `window opened, session not saved` outcome, which also covers the ignored `False` from `update_session_status`.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-25

**Findings**:

pr_info/steps/step_3.md:28 — low — The plan only says "wrap the fetch in `try`", which leaves out the `IssueManager(repo_url=...)` constructor. If the constructor fails (for example, no token), the error reaches `_prepare_restart` and is reported as `restart preparation failed: …` instead of the issue table's `issue fetch failed`. State that the `try` covers both the `IssueManager` construction and `get_all_cached_issues`.

pr_info/steps/step_3.md:6 — low — The prompt says all the new tests fail against step 2's fall-through, but two of them pass there. `test_rate_limit_in_each_preparation_step_propagates` and `test_status_is_stored_before_the_branch_check` pin behaviour that already exists. The same prompt also leaves `launch_session_window` out of the functions it changes, although WHAT (line 23) and HOW list it. Reword it so the implementer doesn't take those passing tests as a mistake.

**Decisions**:

tasks

- In pr_info/steps/step_3.md:28, say that the `try` must cover both the `IssueManager(repo_url=...)` construction and the `get_all_cached_issues` call. A constructor failure, such as a missing token, must then be reported as the issue table's `issue fetch failed` and not reach `_prepare_restart` as `restart preparation failed: …`.
- In the prompt of pr_info/steps/step_3.md:6, add `launch_session_window` to the list of functions the step changes, matching WHAT (line 23) and HOW. Also reword the claim that all new tests fail against step 2: say that `test_rate_limit_in_each_preparation_step_propagates` and `test_status_is_stored_before_the_branch_check` already pass and are there to pin existing behaviour.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
