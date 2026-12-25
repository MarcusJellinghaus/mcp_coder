# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

pr_info/steps/step_3.md:73 — medium — `test_rate_limit_reraise.py` has no restart-side single-fetch cases. Its two restart tests (`test_prepare_branch_limit_propagates`, `test_limit_after_restart_keeps_restarted_session`) cover rate limits during branch preparation, which is still in scope. They only fail because they patch `{RESTART}.IssueManager`, a name step 3 removes, so `monkeypatch.setattr` raises AttributeError. The item should say: keep both tests and remove the `IssueManager` patch. As written, it invites deleting coverage that is still valid.
pr_info/steps/step_1.md:26 — low — The `unknown` field comments in `types.py` and `assessment_layers.py` ("issue facts not available (fetch_missing=False)") only become wrong with step 2. Step 2's WHERE list leaves out both files, and step 1 only says "the IssueFacts / IssueState field comments". Name the `unknown` comment update explicitly in one step, preferably step 2.
pr_info/steps/step_2.md:102 — low — The catch-all names only direct `build_assessments` callers. Some tests reach `build_assessments` through `run_launch_cycle` / `collect_status` with a patched empty `build_cached_issues_by_repo` (`tests/cli/commands/coordinator/test_vscodeclaude_cli.py`, `test_active_set_invariant.py`, `test_explain.py`). An empty cache becomes unknown in step 2, so these files need checking in the same step.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 73), rewrite the test_rate_limit_reraise.py item: keep test_prepare_branch_limit_propagates and test_limit_after_restart_keeps_restarted_session, because they still cover rate limits during branch preparation. Only remove their monkeypatch of {RESTART}.IssueManager, which step 3 deletes. Do not tell the implementer to delete these tests.
- In pr_info/steps/step_2.md, add types.py and assessment_layers.py to the WHERE list. Add an explicit instruction to update the `unknown` field comments in both files, which currently say 'issue facts not available (fetch_missing=False)', so they describe the new meaning: an issue that can't be loaded is unknown. In pr_info/steps/step_1.md (around line 26), narrow the 'IssueFacts / IssueState field comments' item so it no longer covers the `unknown` comment.
- In pr_info/steps/step_2.md (around line 102), extend the catch-all to tests that reach build_assessments indirectly through run_launch_cycle / collect_status with a patched empty build_cached_issues_by_repo. Name tests/cli/commands/coordinator/test_vscodeclaude_cli.py, test_active_set_invariant.py and test_explain.py as files to check and update in step 2, because an empty cache now produces unknown assessments.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-25

**Findings**:

pr_info/steps/step_3.md:74 — high — The TESTS item says "adapt any test that asserted the cache copy. There should be none." That is wrong. `tests/workflows/vscodeclaude/test_cycle_hub.py` has two such tests in `TestSuppliedCache`. `test_no_cache_build_and_no_fetch` asserts `passed is not supplied`. `test_caller_dict_unchanged_by_restart` writes into the dict restart receives, then asserts the caller's dict is unchanged and `received[0] is not supplied`. Both fail once step 3 removes `dict(cached_issues_by_repo)` in `cycle.py`. Name both tests and say how to change them: assert that the same dict is passed through and that restart does not write to it.
pr_info/steps/step_2.md:91 — low — The unknown-case table misses one case from decision 7: a non-empty cache with no entry for the session's repo, and a single fetch that fails or doesn't return the issue. It should give unknown facts and leave the cache unchanged. The issue's "Done when" asks for a test of every unknown case, so add this row next to "repo entry without the issue, fetch returns `None`".

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 74), replace 'adapt any test that asserted the cache copy. There should be none.' with the two tests that will break in tests/workflows/vscodeclaude/test_cycle_hub.py::TestSuppliedCache. First, test_no_cache_build_and_no_fetch: change `passed is not supplied` to assert that the supplied dict is passed through as the same object (`passed is supplied`). Second, test_caller_dict_unchanged_by_restart: drop the write into the received dict and the `received[0] is not supplied` assertion. Instead assert that restart receives the caller's dict itself and leaves its contents unchanged, i.e. restart does not write to it.
- In pr_info/steps/step_2.md (around line 91), add a row to the unknown-case table next to 'repo entry without the issue, fetch returns `None`': a non-empty cache with no entry for the session's repo, where the single fetch fails or doesn't return the issue. Expected result: unknown facts and the cache unchanged. Add a matching test to that step's test list.

**Changes**:

applied
applied
applied: step 2's list of unknown cases is the parametrized test in test_assessment_unknown.py, so the new row is also that test's new case. I did not add a separate test.

## Round 3 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
