# review-plan review log 1

## Round 1 — 2026-12-14

**Findings**:

pr_info/steps/summary.md:58 — high — The plan covers only the case where #1835 lands after this PR ("#1835 applies its withholding helper here if it lands after this issue"). #1835 is already at status-06:implementing, so it may well land first. #1835 cannot apply the helper itself because the serialiser doesn't exist yet. The issue's Decision 1 and its Done-when ("If #1835 has landed: `--json` withholds untrusted bodies") then make this PR responsible. The plan has no step for that case, so the generic `_to_json` would put raw untrusted comment bodies into LLM input. Fix: add a conditional task to step 3, with a test: if a comment row type exists at implementation time, apply #1835's withholding helper in `_to_json`.

pr_info/steps/step_2.md:30 — medium — `part_errors()` lists only `github` and `jenkins`. If #1835 (`comments_error`) or #1836 (`pr_error`) merges first, this PR has to wire those fields in, and nothing in the plan says so. Otherwise the "every part failed" exit code (`all(part_errors().values())`) ignores those parts. Fix: add a conditional instruction to include any `*_error` field present on `IssueTimeline` at implementation time, with a test.

pr_info/steps/step_4.md:94 — medium — For the cwd remote, `_resolve_repo` treats every `ValueError` from `resolve_repo_section` as "no section". `load_config()` also raises `ValueError` for an unreadable or malformed `config.toml` (`utils/user_config.py:63-66`). A broken config is then hidden: the command exits 0, and the Jenkins part reports the misleading `no executor_job_path for <owner/repo>`. Fix: catch only the no-match case, for example by letting config-load errors propagate to the exit-2 handler or by matching the "No coordinator section matches" prefix, and add a test.

pr_info/steps/step_5.md:28 — low — Step 5 edits the `services/issue_timeline` row in `docs/hub/architecture.md`, but that row still says "table and text renderers (`render.py`)". After step 3, `render.py` also has the JSON renderer (`timeline_json`); update the same row to mention it.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (and the matching line in pr_info/steps/summary.md:58), add a conditional task for the case where #1835 lands first: if a comment row type and #1835's withholding helper exist at implementation time, apply that helper in `_to_json` so `--json` withholds untrusted comment bodies. Add a test asserting that an untrusted comment body does not appear in the JSON output.
- In pr_info/steps/step_2.md:30, add a conditional instruction: `part_errors()` must include every `*_error` field on `IssueTimeline` at implementation time (e.g. `comments_error` from #1835, `pr_error` from #1836), not only `github` and `jenkins`. Add a test showing that the 'every part failed' exit code accounts for those parts.
- In pr_info/steps/step_4.md:94, change `_resolve_repo` so it treats only the no-match case from `resolve_repo_section` as 'no section' (e.g. match the 'No coordinator section matches' message, or keep `load_config()` errors out of the try block). Config-load errors from an unreadable or malformed config.toml must reach the exit-2 handler. Add a test where a broken config causes exit 2 instead of a misleading Jenkins 'no executor_job_path' message.
- In pr_info/steps/step_5.md:28, extend the `services/issue_timeline` row edit in docs/hub/architecture.md so it also names the JSON renderer (`timeline_json`) in `render.py`, next to the table and text renderers.

**Changes**:

applied
applied
applied
applied
applied
