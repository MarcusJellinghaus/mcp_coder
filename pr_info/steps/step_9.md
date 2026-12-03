# Step 9: Documentation

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_9.md`). Implement step 9 only
> (documentation; the one Python change is a module docstring). Run `run_format_code`, then
> pylint, pytest (unit markers, `-n auto`) and mypy, and fix until all pass. Produce exactly one
> commit.

## WHERE / WHAT

1. `docs/getting-started/label-setup.md`, section "Ignore labels": after the sentence "Issues with
   any of these labels ... are not processed by ...", add: an issue with an open native GitHub
   "blocked by" link is skipped the same way; the skip ends by itself when the blocker closes,
   also across repos. A just-added link can be missed for a while (issue-cache search lag); a
   label change is seen at once, so the `blocked` label stays the reliable guard. vscodeclaude
   keeps an existing session for a natively blocked issue (`Blocked (dependency)`) instead of
   deleting it.
2. `docs/coordinator-vscodeclaude.md`:
   - PR-health "Selected:" sentence: "... no `ignore_labels` label and no open native blocker".
   - "Session States" table: add the row
     `| Blocked (dependency) | Closed | Exists | Open native "blocked by" issue; restarts once the blocker closes | Blocked (dependency) |`.
   - "Automatic behavior": one bullet: a natively blocked session is neither restarted nor
     deleted by `--cleanup`; a label-blocked, stale, closed or unassigned one is still deleted.
3. `src/mcp_coder/config/labels_schema.md` (line "Issues carrying an ignore label are skipped by
   mcp-coder."): add "Issues with an open native GitHub "blocked by" link are skipped the same
   way."
4. `tools/jenkins_status_check.md` (coordinator bullet): "... skips issues with an
   `ignore_labels` label (...) or an open native "blocked by" link."
5. `src/mcp_coder/workflows/vscodeclaude/__init__.py` module docstring (stale today):
   - "Status Table Indicators": replace `- Blocked (label): Issue has ignore label` with
     `- Blocked (dependency): Open native blocker; kept, not restarted` and note that a
     label-blocked session shows `→ Delete (with --cleanup)`.
   - "Restart Behavior" table: the `Blocked = Yes` rows get Action `Delete (with --cleanup)`
     instead of `Skip`, and Indicator `→ Delete (with --cleanup)` instead of `Blocked (label)`;
     add a row `| Any | Any | Closed | Clean | Native | - | Hold | Blocked (dependency) |`.
   - "Priority Order for Restart Decisions" (match the step 7 decision order):
     - replace item 3 with "Ignore label → → Delete (with --cleanup)" (label case only);
     - insert, as the last check before "Normal flow → → Restart", "Open native blocker →
       Blocked (dependency); replaces only a Restart that already passed the guard". A stale,
       closed or unassigned session is still deleted, and the guard's skip ("just went
       inactive, confirming next run") still beats it.
6. `.claude/CLAUDE.md` tool table: after the sub-issues row add
   `| Issue blocked-by links (add, remove) | `mcp__mcp-workspace__github_issue_blocked_by_add`, `github_issue_blocked_by_remove` |`.
7. `docs/repository-setup/claude-permissions/tool-inventory.md`, section 1: after the
   "GitHub sub-issues" row add
   `| GitHub blocked-by links | — | | | github_issue_blocked_by_add, github_issue_blocked_by_remove | – | ✓ |`
   (write tools that prompt, like the sub-issue add/remove tools).

## HOW

Keep each addition to one or two sentences. No changes to code behaviour.

## TESTS

None new (documentation only). Run the checks above to confirm nothing broke.

## Commit message

`docs: describe skipping issues with open native blockers`
