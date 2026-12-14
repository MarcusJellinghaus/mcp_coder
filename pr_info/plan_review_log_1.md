# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

pr_info/steps/step_6.md:55 — medium — The tooltip is built as `"<qt>" + html.escape(row.tooltip)`, which makes Qt treat it as rich text. Rich text ignores newlines, but step_5.md:73 builds the tooltip from the Details text plus the label names, so a multi-line tooltip shows as one run-on line. Either make the step 5 tooltip a single line, or replace `\n` with `<br>` after escaping, and add a dialog test for it.
pr_info/steps/step_6.md:67 — low — In `set_payload`, `notes` can hold `None` (an empty `jenkins_note`). `setVisible(bool(notes))` then shows an empty label. Drop the `None` entries before both `setText` and `setVisible`.
pr_info/steps/step_1.md:25 — low — The rewritten `build_issue` repeats `_issue_of`'s `parse → repos.by_name → (full_name, issue), step` lookup, so the same logic lives in two places. Keep one copy: for example, `_issue_of` takes a `BuildName | None` and `build_issue` passes `parse_build(build)` to it.
pr_info/steps/step_3.md:11 — low — `timeline.py` gets two test files (`test_events.py` from step_2.md:14, plus `test_build_timeline.py`). The knowledge base requires one test file per module, so use `tests/services/issue_timeline/test_timeline.py`, or say why the split is needed.
pr_info/steps/step_4.md:11 — low — WHERE lists only `load.py`, `tach.toml` and `test_load.py`, but WHAT adds `IssueTimeline` to `timeline.py` (step_4.md:20). Add `timeline.py` to WHERE.

**Decisions**:

tasks

- In pr_info/steps/step_6.md (around line 55), after `html.escape(row.tooltip)` replace `\n` with `<br>`, so a multi-line tooltip built in step 5 (step_5.md:73) keeps its line breaks under `<qt>` rich text. Add a dialog test to step 6 that checks a multi-line tooltip renders with `<br>` separators.
- In pr_info/steps/step_6.md (around line 67), have `set_payload` drop `None` entries from `notes` before calling `setText` and `setVisible(bool(notes))`, so an empty `jenkins_note` doesn't show an empty label. Add a test for that case.
- In pr_info/steps/step_1.md (around line 25), remove the duplicate lookup: change `_issue_of` to take a `BuildName | None`, and have `build_issue` call `_issue_of(parse_build(build))` instead of repeating the parse → repos.by_name → (full_name, issue), step logic.
- Use one test file for `timeline.py`: merge `test_events.py` (step_2.md:14) and `test_build_timeline.py` (step_3.md:11) into `tests/services/issue_timeline/test_timeline.py`, and update step_2.md, step_3.md and any later step that refers to them.
- In pr_info/steps/step_4.md, add `timeline.py` to the WHERE section, since WHAT adds `IssueTimeline` to it (step_4.md:20).

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-14

**Findings**:

pr_info/steps/step_6.md:68 — medium — `set_payload` builds the note lines itself (GitHub reason, Jenkins reason or `jenkins_note`, "no history"), and `timeline_text` in step_5.md:81 builds the same header lines separately. That is two copies of one rule, and they can drift apart. Add one helper to `render.py` (e.g. `notes(timeline) -> list[str]`), use it in both `timeline_text` and the dialog, and test it once in `test_render.py`.
pr_info/steps/step_1.md:10 — low — `parse_build` is meant to be the one LABEL-else-display-name parser, but `hub/core/assess/jenkins_cell.py:67-68` and `hub/core/assess/jenkins_mismatch.py:60` still call `parse_build_name(build.label or build.display_name)` inline. Switch both call sites to `parse_build(build)` in this step.

**Decisions**:

tasks

- Add one helper to `render.py`, e.g. `notes(timeline) -> list[str]`, that builds the note lines: GitHub reason, Jenkins reason or `jenkins_note`, and "no history". In pr_info/steps/step_5.md (around line 81), have `timeline_text` use it for its header lines. In pr_info/steps/step_6.md (around line 68), have `set_payload` use it instead of building the lines itself. Test the helper once in `test_render.py`.
- In pr_info/steps/step_1.md (around line 10), switch the inline `parse_build_name(build.label or build.display_name)` calls in `hub/core/assess/jenkins_cell.py` (lines 67-68) and `hub/core/assess/jenkins_mismatch.py` (line 60) to `parse_build(build)`, so `parse_build` is the only LABEL-else-display-name parser.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-14

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
