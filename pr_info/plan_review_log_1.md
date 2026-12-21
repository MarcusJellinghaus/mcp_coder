# review-plan review log 1

## Round 1 — 2026-12-21

**Findings**:

`pr_info/steps/step_4.md:71` — medium — Step 4 assumes the skill still has the `--inspect` text because #1878 is not merged. The issue says to edit whichever text is on the base branch, and #1878 is already at status-06:implementing, so it may merge first. Make the `unresolved` row edit conditional: if #1878 has merged, findings without a block point to `tools/jenkins_download_log.sh`, not `tools/jenkins_watch.sh --inspect`.
`pr_info/steps/step_4.md:82` — medium — Same root cause: "Only the findings printed without a block … need the `--inspect` download" will name a deleted tool if #1878 merges first. Name the download command that is actually on the base branch.
`pr_info/steps/step_1.md:97` — low — The `# pylint: disable=too-many-arguments` note covers only `WatchBase.__init__`. `EpicWatch.__init__` also reaches six arguments with `fetch_log` (self + 5, pylint default max 5), so CI pylint will flag it too. Add the same note to the `epic_watch.py` section.
`pr_info/steps/summary.md:33` — low — Issue decision 1 says the fetch callable is a "`create_watch` / `run_watch` parameter", but the plan leaves `run_watch` unchanged. That is acceptable (KISS: the CLI only uses the default), but the plan should say it is a deliberate departure from the issue text.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 71), make the edit to the `unresolved` row depend on what the base branch has: if #1878 has merged, findings without a block point to `tools/jenkins_download_log.sh`; if it has not, they point to `tools/jenkins_watch.sh --inspect`. Tell the implementer to check the base branch before editing.
- In pr_info/steps/step_4.md (around line 82), change the sentence "Only the findings printed without a block … need the `--inspect` download" so it names the download command that is on the base branch. Apply the same condition: `tools/jenkins_download_log.sh` if #1878 has merged, `tools/jenkins_watch.sh --inspect` if it has not.
- In pr_info/steps/step_1.md, in the `epic_watch.py` section, add the same `# pylint: disable=too-many-arguments` note for `EpicWatch.__init__`. Adding `fetch_log` gives it six arguments counting self, over pylint's default limit of 5.

**Changes**:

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
