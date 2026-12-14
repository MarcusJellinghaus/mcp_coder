# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_3.md:62` — high — Tool calls come only from `tool_timings`, which keeps just `type == "tool_use_start"` events (`tools/mlflow/_mlflow_trace.py:231`). langchain's blocking `{name, args, result}` entries have no `type`, so those calls are dropped. Decision 5 says they must be listed by name without times. Add handling for them (in `build_llm` or in the moved `tool_timings`) and a step-3 test for a trace with no `type`.
`pr_info/steps/step_2.md:67` — medium — The ALGORITHM calls `artifact_dir(uri)`, but `uri` is bound to the tracking URI on line 62. It must use each row's `r.artifact_uri`, and the `artifacts_unreadable` message must name that run's artifact URI.
`pr_info/steps/step_4.md:46` — low — The "loaded" check is written three ways: `_rows` uses `llm.error is None` for the intervals and `error is None and store is not None` for the hole label, and `header_lines` uses `BuildPhases.llm_loaded`. Define it once (for example `LlmPart.loaded`) so self-time, gaps and labels can't disagree.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 62), add handling for langchain's blocking tool-call entries ({name, args, result} with no `type` field), either in `build_llm` or in the moved `tool_timings`, so that per Decision 5 they are listed by name without times. Also add a step-3 test case for a trace whose tool entries have no `type`.
- In pr_info/steps/step_2.md (around line 67), change the ALGORITHM to call `artifact_dir(r.artifact_uri)` for each row instead of `artifact_dir(uri)`, because `uri` is bound to the tracking URI on line 62. Make the `artifacts_unreadable` message name that run's artifact URI.
- In pr_info/steps/step_4.md (around line 46), define the 'LLM data loaded' check once, for example as an `LlmPart.loaded` property. Use it everywhere the check appears now: the `_rows` intervals (`llm.error is None`), the `_rows` hole label (`error is None and store is not None`) and `header_lines` (`BuildPhases.llm_loaded`), so self-time, gaps and labels can't disagree.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

`pr_info/steps/step_3.md:71` — high — An open step (has `started_at`, no `ended_at`) is given its run's `end_ms` as its end whenever the run has one. That value is often earlier than the step's start. When MLflow resumes a run, `update_run_info` only overwrites `end_time` when a new one is passed (`sqlalchemy_store.py:1303`), so a resumed run keeps the previous step's `end_time` until `end_run` is called again. A hard-killed step N≥1 in a resumed run would therefore end before it starts: the End cell is earlier than Start, the duration is negative, and the interval is silently dropped. Use the run's end only when it is later than the step's start, otherwise the build's end. Add a step-3 test for an open step whose run `end_ms` is earlier than its start.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (around line 71), change how an open step (has `started_at`, no `ended_at`) gets its end. Use the run's `end_ms` only when it is later than the step's start; otherwise use the build's end. A resumed run keeps the previous step's `end_time`, so without this a hard-killed step can end before it starts. Add a step-3 test for an open step whose run `end_ms` is earlier than its start, and assert that the end falls back to the build's end.

**Changes**:

applied
applied
