# review-plan review log 1

## Round 1 — 2026-12-11

**Findings**:

`pr_info/steps/step_7.md:58` — medium — `_ok_facts` treats `llm_stats is None` as "git-only rebase". But `run_rebase_workflow` can still exit 0 with `stats=None` through "Already current with origin/<base>; nothing to do" (step_4.md:82 sets stats only on the force-push exit). `rebase_with_llm_fallback` then returns `ok` without stats, so the run prints `Rebase 2/2: LLM rebase …` and then the wrong end line `Fix conflict: ok - git-only rebase`. Fix: in `rebase_with_llm_fallback`, always set `llm_stats` (e.g. zero stats) when the LLM path reached `ok` (step_6.md:40), or derive the facts from a flag rather than from stats being None.
`pr_info/steps/step_4.md:82` — medium — The rule "`stats` is None on every exit except the force-push success" has no test for the LLM path's exit-0 no-op ("Already current …"), so the mismatch above goes untested. Add a step 6 or step 7 test: the LLM path returns exit 0 without a push, and the run must not print "git-only rebase".
`pr_info/steps/step_1.md:84` — low — The doc sentence says interactive `mcp-coder rebase` "logs `Aborted: <reason>` instead of `LLM rebase failed: <reason>`". Under the step 3 `_end` logic, interactive exit 2 (guards, base, branch check) still logs the bare reason at ERROR, not `Aborted:`. The doc should say "`Aborted: <reason>` (exit 1 / push rejected), ERROR on exit 2".
`pr_info/steps/step_7.md:30` — low — `_PLAIN_REASONS["branch_moved"]` puts the literal placeholder `origin/<branch>` into the WARNING end line. That breaks the plain-words rule (rule 6), and the branch name is already in scope in `body()`. Fill it in, e.g. format with `branch`.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 40, rebase_with_llm_fallback), specify that llm_stats is always set (zero stats when run_rebase_workflow returns stats=None) whenever the LLM path reaches `ok`, including the exit-0 'Already current with origin/<base>; nothing to do' path; alternatively, in pr_info/steps/step_7.md:58, have _ok_facts take an explicit llm_used flag instead of treating `llm_stats is None` as git-only. Either way, an LLM-path run must never end with 'Fix conflict: ok - git-only rebase'.
- In pr_info/steps/step_6.md or step_7.md, add a test: the LLM path returns exit 0 with no push and stats=None ('Already current ...'). Assert the end line does not contain 'git-only rebase' and does report the LLM rebase outcome.
- In pr_info/steps/step_1.md:84, correct the doc sentence: interactive `mcp-coder rebase` logs `Aborted: <reason>` for exit 1 / push rejected, and logs the bare reason at ERROR for exit 2 (guards, base, branch check). Keep it consistent with the step 3 `_end` logic.
- In pr_info/steps/step_7.md:30, replace the literal `origin/<branch>` placeholder in _PLAIN_REASONS['branch_moved'] with the actual branch name, e.g. a format string filled in with `branch` in body(). Specify a test assertion that the WARNING end line contains the real branch name and no '<branch>' placeholder.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-11

**Findings**:

`pr_info/steps/step_7.md:110` — medium — Line set 3 (conflict → LLM failed) will not produce the expected lines as specified. `rebase_with_llm_fallback` always runs `run_rebase_workflow(..., automated=True)`, so the fix loop calls the unpatched `_marker_filter_text(tmp_path, True, [])`. That function first calls the real `llm_permissions`, which logs `WARNING: No toolkit grants`. It then calls `load_toolkit(tmp_path)`, which raises. `run_rebase_workflow`'s broad except catches this and logs `ERROR: Rebase failed: …`, so the run never reaches `LLM rebase failed: 1 unfixed regression(s); pre-rebase state restored`. Fix: add `monkeypatch.setattr(mcp_coder.workflows.rebase, "_marker_filter_text", ...)` to this test's LLM-part patches, as `tests/workflows/rebase/test_workflow_regression.py:53` does for its automated fix-loop test.

**Decisions**:

tasks

- In pr_info/steps/step_7.md (around line 110, line set 3: conflict → LLM failed), add `monkeypatch.setattr(mcp_coder.workflows.rebase, "_marker_filter_text", ...)` to the test's LLM-part patches, as tests/workflows/rebase/test_workflow_regression.py:53 does. Without it, the automated fix loop calls the real llm_permissions and load_toolkit(tmp_path), and the run ends with 'ERROR: Rebase failed: …' instead of the expected 'LLM rebase failed: 1 unfixed regression(s); pre-rebase state restored'. Check that the expected output lines in the plan match what the patched run produces.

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
