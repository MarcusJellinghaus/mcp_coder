# review-plan review log 1

## Round 1 — 2026-12-04

**Findings**:

`pr_info/steps/step_3.md:14` — medium — The precondition compares `command_templates.py` against `origin/main` (`git diff origin/main --stat`). If `origin/main` gets new commits that touch this file after the branch was cut, the diff is non-empty even though nothing local changed, and the step blocks for no reason. What the probe actually needs is a file with no uncommitted edits and no changes from steps 1–2, so check against `HEAD` (`git diff HEAD --stat` on that path) or against the merge-base from `get_base_branch`.
`pr_info/steps/step_3.md:84` — low — The new test checks that `MCP_TIMEOUT` is absent only from the 2 fix-conflict templates. Once the temporary probe is deleted, nothing keeps the export out of the other 12 workflow templates, and keeping it out is the intended behaviour change. Iterating over `WORKFLOW_TEMPLATES.values()` would cover all 14 at no extra cost.
`pr_info/steps/step_2.md:1` — low — Step 2 changes one import plus a 3-line deletion and has no new test, so it is too small for its own step. Merging it into step 1 gives one "single source in `claude_settings`, used by `env.py` and `session_setup.py`" commit (the planning principles say to merge tiny steps).

**Decisions**:

tasks

- In pr_info/steps/step_3.md:14, change the precondition so it compares command_templates.py against HEAD (e.g. `git diff HEAD --stat -- <path to command_templates.py>`) instead of `origin/main`, so new upstream commits on main can't block the step when nothing changed locally.
- In pr_info/steps/step_3.md:84, change the planned test so it asserts `MCP_TIMEOUT` is absent from every template in `WORKFLOW_TEMPLATES.values()` (all 14), not only the 2 fix-conflict templates.
- Merge pr_info/steps/step_2.md into pr_info/steps/step_1.md as one step: single source in `claude_settings`, used by `env.py` and `session_setup.py`. Delete step_2.md, renumber the later step files, and update any cross-references in the remaining steps and in the plan summary.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-04

**Findings**:

`pr_info/steps/step_3.md:9` — low — Step 3 only changes the "Set by" column of two rows in `environments.md`. That is too small for its own commit, and it describes the template change made in step 2. Until step 3 lands, the step-2 commit leaves `environments.md` still saying `command_templates.py` sets `MCP_TIMEOUT` for every template. The planning principles say to merge tiny or intertwined steps, so fold the doc edit and the acceptance greps into step 2.

**Decisions**:

tasks

- Merge pr_info/steps/step_3.md into pr_info/steps/step_2.md so the template change and its doc update land in one commit: move the `environments.md` "Set by" edits for the two rows and the acceptance greps into step 2, delete step_3.md, renumber any later step files, and update cross-references in the remaining steps and in the plan summary.

**Changes**:

applied
applied

## Round 3 — 2026-12-04

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
