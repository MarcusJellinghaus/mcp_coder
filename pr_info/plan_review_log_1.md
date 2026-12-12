# review-plan review log 1

## Round 1 — 2026-12-12

**Findings**:

pr_info/steps/summary.md:43 — medium — The issue's acceptance criterion "PR description: walk-through of the lane order (hand-built edges / `rank_work`)" is not assigned to any step or tracker task. The steps commit only. The PR is created later by the automated workflow, which will not run the `.scratch/test_probe_1795.py` probe or paste its output. Fix: make it an explicit task, either at the end of step 3 or under TASK_TRACKER "Pull Request". The task runs the probe, writes the order and markers where PR creation picks them up, then deletes the probe.
pr_info/steps/step_1.md:26 — low — The new `Start:` bullet goes directly before "Build and show the status table" and says "after reading the journals". But the journal read (held set, latest `merge on|off`) is only described inside that later bullet, so the text order is the reverse of the order it describes. Put the journal read first in the bullet, or say "after reading the journals (next bullet)".
pr_info/steps/step_2.md:20 — low — The epic-mode work order appends "the `add` issues". In SKILL.md, `add <entry>` exists only in list mode ("Flow" → List mode), so in epic mode this clause points to nothing. Either define what an epic-mode mid-run addition is, or drop `add` from the epic-mode sentence. List mode already keeps list order.
pr_info/steps/step_1.md:21 — low — Step 1 renames "opt-in" to "merge on/off" throughout SKILL.md but leaves the stale wording in `test_epic_run_is_user_only`'s docstring ("merges through ``epic-run-operator`` after the run's opt-in") in the same test file it edits. Change it to "when merge is on for the run" as a Boy Scout fix.

**Decisions**:

tasks

- Close the unassigned acceptance criterion "PR description: walk-through of the lane order (hand-built edges / `rank_work`)" (pr_info/steps/summary.md:43). Add an explicit task under the TASK_TRACKER "Pull Request" section, or at the end of step 3. The task runs `.scratch/test_probe_1795.py` and writes the resulting lane order and markers to the place PR creation reads its description from. Then it deletes the probe file.
- In pr_info/steps/step_2.md:20, remove the `add` issues from the epic-mode work-order sentence. In SKILL.md, `add <entry>` exists only in list mode, and list mode already keeps list order.

**Changes**:

applied
not applied: there is no file the task could write to. PR creation (generate_pr_summary → get_pr_diff in src/mcp_coder/workflow_steps/pr_description.py) asks the LLM to write the description from the compact branch diff, with exclude_paths=["pr_info/"]. A step task therefore cannot put the walk-through into the description. Editing TASK_TRACKER would not help either: step 0 regenerates it.
applied

## Round 2 — 2026-12-12

**Findings**:

pr_info/steps/step_1.md:29 — low — "Each entry's `warning` → one line to the user and a journal line" doesn't limit warnings to the keys the skill uses. The all-keys `--json` output also carries warnings for `coordinator.cache_refresh_minutes` and `coordinator.dispatch_delay_seconds`, so the user would be shown and journaled warnings about settings `/epic_run` ignores. Design 1 filters to `epic_run.*` and `coordinator.executor_capacity`; limit the warnings to those three keys.

**Decisions**:

tasks

- In pr_info/steps/step_1.md:29, show and journal `warning` only for the three keys the skill uses: `epic_run.*` and `coordinator.executor_capacity`. This matches the Design 1 filter. Warnings for `coordinator.cache_refresh_minutes`, `coordinator.dispatch_delay_seconds` and any other key are not shown and not journaled.

**Changes**:

applied
applied

## Round 3 — 2026-12-12

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
