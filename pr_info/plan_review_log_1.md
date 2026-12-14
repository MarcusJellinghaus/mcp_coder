# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

`pr_info/steps/step_2.md:48` — medium — Moving `_PHASE_LINE` capture to "from `phase=` to end" and matching `_PHASE_FIELDS` separately leaves two cases unspecified. (1) A console line or JSON message with `phase=` but no `event=start|end` (or an earlier unrelated `phase=` token) should be skipped, not crash on a failed match. (2) `last` should be updated only after `_PHASE_FIELDS` matches. Today's single regex skips such lines and leaves `last` untouched. State both rules in HOW/ALGORITHM and add an ignored-line test for a console `phase=` line without `event=`.
`pr_info/steps/step_2.md:81` — low — `datetime.fromisoformat(ts)` is not guarded. A malformed `timestamp` string raises `ValueError` and aborts the whole file read. A naive string silently becomes a local-time epoch. Return `None` on `ValueError` and on a naive result, matching the other "ignored record" cases at lines 108-112.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 48, HOW/ALGORITHM): state that a console line or JSON message containing `phase=` whose `_PHASE_FIELDS` match fails (no `event=start|end`, or an earlier unrelated `phase=` token) is skipped without raising, and that `last` is updated only after `_PHASE_FIELDS` matches, so the current single-regex behaviour is kept. Add a planned ignored-line test for a console `phase=` line without `event=`.
- In pr_info/steps/step_2.md (around line 81): specify that the `datetime.fromisoformat(ts)` parse returns `None` when it raises `ValueError` and when the result is naive (no tzinfo), the same as the other ignored-record cases at lines 108-112. Add planned tests for a malformed timestamp and a naive timestamp.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

`pr_info/steps/step_2.md:68` — low — The plan changes the MCP-server-log count in `build_timeline.main()` (`"/logs/mcp_"` and not `"/logs/mcp_coder_"`), but no test covers it. The same goes for the `mcp_coder_*.jsonl` artifact filter at line 64. Both are "Done when" items in the issue, and `build_timeline.main()` has no test today. Possible fix: move the two path filters into a small pure helper, e.g. `jsonl_logs(paths)` / `is_mcp_server_log(path)`, and test it in `test_build_timeline.py` with one `mcp_coder_*.jsonl` path, one `mcp_tools_py_*.log` path and one other artifact path.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around lines 64-68): move the `mcp_coder_*.jsonl` artifact filter and the MCP-server-log check (`"/logs/mcp_"` but not `"/logs/mcp_coder_"`) in `build_timeline.main()` into a small pure helper (e.g. `jsonl_logs(paths)` / `is_mcp_server_log(path)`). Plan a test for it in `test_build_timeline.py` using one `mcp_coder_*.jsonl` path, one `mcp_tools_py_*.log` path and one unrelated artifact path.

**Changes**:

applied
applied

## Round 3 — 2026-12-14

**Findings**:

`pr_info/steps/step_2.md:76` — medium — The plan fixes the `"/logs/mcp_"` MCP-server-log count only in `build_timeline.main()`. `tools/workflow_timing/logging_coverage.py:161` (`mcp_logs = sum(1 for p in paths if "/logs/mcp_" in p)`) uses the same filter. Once this feature ships, it will count every archived `mcp_coder_*.jsonl` file in its `mcp_server_logs` column. Fix: use `is_mcp_server_log` there too, and list `logging_coverage.py` in WHERE and in the summary's Files table.

**Decisions**:

dismiss

**Changes**:

dismiss
