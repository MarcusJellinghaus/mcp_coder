# review-implementation review log 1

## Round 1 — 2026-12-19

**Findings**:

`src/mcp_coder/workflows/coordinator/cycle.py:162` — medium — The flag-off WARNING gives `mcp-coder gh-tool set-status status-01:created` with no `--issue N`. Without `--issue`, set-status takes the issue number from the current branch name, and a `status-11` issue has no branch yet. Run as printed, the command fails or relabels whichever issue owns the checked-out branch. Print `--issue <N>` and say to run it in that repo's checkout; update the assertion at `tests/workflows/coordinator/test_cycle_issue_conversation.py:58`.
`docs/processes-prompts/processes/11-automated-issue-analysis.md:7` — medium — The recovery commands `mcp-coder gh-tool set-status status-11:issue-analysis-bot` (lines 7, 53) and `set-status status-01:created` (line 55) leave out `--issue <N>`. Analysis issues have no branch, so these commands target the wrong issue or fail. Add `--issue <N>`.
`docs/processes-prompts/claude_cheat_sheet.md:133` — low — The restart command `set-status status-11:issue-analysis-bot` has no `--issue <N>`. Same problem as above, and the same fix applies to `docs/processes-prompts/processes/failure-handling.md:60` and `docs/processes-prompts/github_Issue_Workflow_Matrix.html:916,926,936`.

**Decisions**:

tasks

- In src/mcp_coder/workflows/coordinator/cycle.py:162, change the flag-off WARNING so the printed recovery command is `mcp-coder gh-tool set-status status-01:created --issue <N>` with the issue's actual number, and say that it must be run in that repo's checkout. Update the assertion at tests/workflows/coordinator/test_cycle_issue_conversation.py:58 to expect `--issue <N>` and the run-location wording.
- In docs/processes-prompts/processes/11-automated-issue-analysis.md, add `--issue <N>` to the recovery commands `mcp-coder gh-tool set-status status-11:issue-analysis-bot` (lines 7 and 53) and `set-status status-01:created` (line 55).
- Add `--issue <N>` to the `set-status status-11:issue-analysis-bot` restart commands in docs/processes-prompts/claude_cheat_sheet.md:133, docs/processes-prompts/processes/failure-handling.md:60 and docs/processes-prompts/github_Issue_Workflow_Matrix.html:916, 926 and 936.

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-19

**Findings**:

`docs/repository-setup/README.md:112` — low — The shared-files row names `mcp-coder define-labels --generate-github-actions`, but the real command is `mcp-coder gh-tool define-labels --generate-github-actions` (as in `docs/cli-reference.md` and `label-setup.md`). Copied as written, it fails.

**Decisions**:

tasks

- In docs/repository-setup/README.md:112, change `mcp-coder define-labels --generate-github-actions` to `mcp-coder gh-tool define-labels --generate-github-actions` so it matches docs/cli-reference.md and label-setup.md.

**Changes**:

applied
applied

## Round 3 — 2026-12-19

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
