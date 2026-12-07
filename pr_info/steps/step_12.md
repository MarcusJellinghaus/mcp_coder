# Step 12 — Docs drift

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_12.md` only. Documentation only. Run pylint, pytest (fast unit tests, `-n auto`) and mypy via the MCP tools to confirm nothing changed, format, and make one commit.

## WHERE

- `docs/hub/data-model.md`
- `docs/hub/open-decisions.md`

## WHAT

`docs/hub/data-model.md`:

- §3 `RowMemory` table, `pending_label` row: cleared when an issue **read** is newer than `build_end` — `issue_read_at = max(RowMemory.refreshed_at, the repo's last_fetched)` through `current_status(..., updated_at=None)`; the issue's `updated_at` is never used (the build writes the label before it ends). Set and cleared by the Jenkins source's memory-update function.
- §3 typed-parts table, footer row: `EXECUTORS` payload is `JenkinsExecutors(summary: ExecutorSummary, waiting: BuildInfo | None)` (hub-side wrapper; `Fact(None)` = Jenkins not configured); add `FINISHED_BUILDS` (`tuple[FinishedBuild, ...]`, finished after hub start, kept 2 h, `sources/jenkins.py`, F2); `CPU` from `sources/cpu.py`.
- §4.7: replace `newest_finished_of_step` with `finished_by_step` (`Mapping[str, BuildInfo]`, newest finished build per step; the mismatch contributor picks the label's step); `queued` is the set of queued steps; footer line: replace `jenkins_error_since` with `SourceState.last_ok` ("Jenkins unreachable (last OK HH:MM)").

`docs/hub/open-decisions.md` D-05: "a running or queued build of the issue" → "a running or queued build of the label's step" (and the same wording in M1).

## HOW

Edit the existing rows in place with `edit_file`; no new sections.

## ALGORITHM

None.

## DATA

None.
