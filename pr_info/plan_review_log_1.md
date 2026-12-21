# review-plan review log 1

## Round 1 — 2026-12-21

**Findings**:

- `pr_info/steps/step_3.md:73` — high — The final leftover search will hit files the allow-list (lines 75-76) doesn't name: every `pr_info/steps/*.md` file (they quote the patterns) and `.claude/skills/epic_run/SKILL.md:181`, where `.scratch/jenkins_watch_epic<epic>_…` matches `watch_epic\b`. Line 78 then says to write `pr_info/.blocked.txt` and stop, so the headless run halts on false positives. Fix: exclude `pr_info/` and allow the run-folder name, or anchor the pattern, e.g. `jenkins_tools[/.]watch_…` or `(?<!jenkins_)watch_(…)\b`.
- `pr_info/steps/step_1.md:98` — medium — The pattern `GROUP_NAME|issue_pattern` also matches kept code: `GROUP_NAMES` in `tests/cli/test_help_anti_drift.py:32`, and `jenkins_issue_patterns.toml` in `src/mcp_coder/jenkins_tools/classify_logs.py`, `tests/jenkins_tools/test_classify_logs.py`, `tests/tools/test_jenkins_launchers.py` and `tools/jenkins_classify_logs.py`. Line 99 expects no hits except the `log_label` parameter, so the implementer gets a contradiction. Use `\bGROUP_NAME\b|\bissue_pattern\(`.
- `pr_info/steps/step_3.md:45` — low — Only the `watch_labels` mention in `docs/hub/data-model.md` gets fixed. Lines 62 and 327 of that file still name the deleted `GROUP_NAME` as the build-name parser. The plan removes `GROUP_NAME` from `architecture.md` for that reason (line 34), so this live doc is left inconsistent. Point both lines at `parse_build_name`.
- `pr_info/steps/step_3.md:65` — low — Line 132 of `tool-inventory.md` will say the `jenkins_watch` skill grants `jenkins_builds` and `jenkins_download_log`. Row 138 of the same file (`tools/jenkins_builds.sh`, `jenkins_download_log.sh` | … | `settings.local.json`) is not updated to add the `jenkins_watch` skill under "Pre-approved by", so the doc contradicts itself.

**Decisions**:

tasks

- In pr_info/steps/step_3.md around line 73, fix the final leftover search so it no longer matches false positives. Exclude `pr_info/` from the search, and anchor the pattern so the `.scratch/jenkins_watch_epic<epic>_…` run-folder name in `.claude/skills/epic_run/SKILL.md` doesn't match, e.g. `(?<!jenkins_)watch_(…)\b` or `jenkins_tools[/.]watch_…`. Then update the allow-list at lines 75-76 so the blocked-file instruction at line 78 only fires on real leftovers.
- In pr_info/steps/step_1.md around line 98, change the search pattern `GROUP_NAME|issue_pattern` to `\bGROUP_NAME\b|\bissue_pattern\(` so it no longer matches `GROUP_NAMES` or `jenkins_issue_patterns.toml`. Make the expected result on line 99 match the new pattern.
- In pr_info/steps/step_3.md (around line 45), add a change for docs/hub/data-model.md: lines 62 and 327 still name the deleted `GROUP_NAME` as the build-name parser. Point both at `parse_build_name`.
- In pr_info/steps/step_3.md (around line 65), also update row 138 of tool-inventory.md (`tools/jenkins_builds.sh`, `jenkins_download_log.sh`): add the `jenkins_watch` skill under "Pre-approved by" so it agrees with the updated line 132.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-21

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
