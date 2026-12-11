# review-plan review log 1

## Round 1 — 2026-12-11

**Findings**:

`pr_info/steps/summary.md:25` — low — The summary says today's per-PR calls "exercise the #479 path" and that no extra probe is needed. That's only half true. Today's calls reach the fake requester through the `side_effect` closure, so nothing reads `repo._requester`, `repo.requester`, `_github_client.requester` or `_Github__requester`. The plan never checks acceptance criterion 3 (the test passes when #479 builds its own `PaginatedList(..., {"per_page": 100}, list_item="workflow_runs")` from one of those attributes). Fix: in `step_1.md`, add a throwaway `.scratch/` probe that runs that call against `pr_manager._github_client.requester` and expects 3 runs, or drop the claim.

**Decisions**:

tasks

- In pr_info/steps/step_1.md, add a throwaway probe in `.scratch/` (e.g. `.scratch/test_probe_1743.py`, deleted when done). It builds `PaginatedList(..., {"per_page": 100}, list_item="workflow_runs")` from `pr_manager._github_client.requester`, the way #479 will, and checks that it yields the 3 fake runs. This verifies acceptance criterion 3. Then fix pr_info/steps/summary.md:25 so it no longer says today's per-PR calls already exercise the #479 path.

**Changes**:

applied
applied

## Round 2 — 2026-12-11

**Findings**:

`pr_info/steps/step_1.md:133` — low — The probe imports `tests.workflows.pr_health.test_checks_warm_cache`, but pytest is configured with `pythonpath = ["src"]` only and the repo has no root `conftest.py`. When pytest runs `.scratch/test_probe_1743.py` alone, only `.scratch/` may be put on `sys.path`, so this import can fail with `ModuleNotFoundError` (my analysis; I did not run it). The step's only failure advice is "fix `_fake_requester()`", which would not fix that. Add a fallback: copy `_fake_requester` into the probe, or add the repo root to `sys.path`.
`pr_info/steps/step_1.md:52` — low — `lambda **kw` accepts keyword arguments only. If #479 calls `repo.get_workflow_runs` with a positional argument, it raises `TypeError`. `assess.py` swallows that error, so it shows up only as wrong counts. Use `lambda *a, **kw` or explain why keyword-only is safe.
`pr_info/steps/step_1.md:93` — low — The rationale is wrong. In PyGithub, `is_not_lazy = False` only prevents eager `complete()` at construction. A `WorkflowRun` still completes lazily through the fake when an attribute missing from the payload is read. Correct the text so the code comment based on it is accurate.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 133), stop the probe from depending on importing `tests.workflows.pr_health.test_checks_warm_cache`. Copy `_fake_requester` into `.scratch/test_probe_1743.py` instead. Also add failure advice that covers a `ModuleNotFoundError`.
- In pr_info/steps/step_1.md (around line 52), change the `get_workflow_runs` fake from `lambda **kw` to `lambda *a, **kw`. That way a positional call from #479 can't raise a `TypeError` that `assess.py` would hide.
- In pr_info/steps/step_1.md (around line 93), correct the `is_not_lazy = False` rationale. It only prevents the eager `complete()` at construction. A `WorkflowRun` can still complete lazily through the fake when it reads an attribute missing from the payload. Make the planned code comment match.

**Changes**:

applied
applied
applied
applied

## Round 3 — 2026-12-11

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
