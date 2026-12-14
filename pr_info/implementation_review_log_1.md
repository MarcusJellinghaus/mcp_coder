# review-implementation review log 1

## Round 1 — 2026-12-14

**Findings**:

`src/mcp_coder/hub/core/engine_commands.py:81` — low — `utc_now()` is read when the job is submitted, not when it runs. When both `hub-action-long` workers are busy with History loads, a running build's `now`/end can be stale: the trailing "pipeline time" row is cut short or missing, and `BuildPhases.now` is earlier than the `get_build` data. Read `now` inside the job instead.
`src/mcp_coder/services/issue_timeline/build_phases.py:209` — low — `running = build.status == "running"` treats an `"unknown"` build (`building=false`, `result=null`, `duration_ms=None`) as finished, so `LogCache` stores a possibly incomplete console for good. Fetch fresh unless the build has a final result.
`pyproject.toml:420` — low — the file-wide `DOC201` ignore for `phase_timeline.py` is explained as covering code "moved verbatim", but it also exempts the new `console_offset` (step 3), which has no `Returns` section. Add the section, or narrow the comment so it covers new code too.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/engine_commands.py (around line 81), read utc_now() inside the submitted job function rather than at submit time, so BuildPhases.now and the trailing pipeline-time row reflect when the job actually runs. Add or adjust a test that shows `now` is taken at execution time.
- In src/mcp_coder/services/issue_timeline/build_phases.py (around line 209), treat a build as cacheable only when it has a final result, not when status != 'running'. An 'unknown' build (building=false, result=None) must fetch the console fresh, and LogCache must not store it. Add a test for the 'unknown' status case.
- Add a Returns section to the docstring of console_offset in phase_timeline.py. Also narrow the pyproject.toml comment (around line 420) for the file-wide DOC201 ignore so it says the ignore is for the code that was moved verbatim, not for new functions.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

`src/mcp_coder/services/issue_timeline/build_phases.py:46` — low — `NO_PHASES_NOTICE` is a second copy of the string that `tools/workflow_timing/build_timeline.py` also defines. Decision 5 says the hub uses the tool's `NO_PHASES_NOTICE`, so the two can drift apart. Keep one definition: the tool can import it from `services.issue_timeline.build_phases`, since it already imports from `src`.

**Decisions**:

tasks

- Remove the duplicate NO_PHASES_NOTICE definition from tools/workflow_timing/build_timeline.py. Import it there from mcp_coder.services.issue_timeline.build_phases so the hub and the tool share one string. Keep or update any tool test that checks the notice so it still passes.

**Changes**:

applied
applied

## Round 3 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
