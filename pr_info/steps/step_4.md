# Step 4 — Analysis lists all cases of the same kind at once

## LLM prompt

Read `pr_info/steps/summary.md` (design change 4) and this file. Implement step 4 only: edit
`.claude/skills/issue_analyse_supervisor/SKILL.md` (workflow step 1) and
`.claude/agents/issue-analyst.md` (deltas list). Do not touch frontmatter. Run the project's
checks and the tests named below, then commit (one commit).

## WHERE

- `.claude/skills/issue_analyse_supervisor/SKILL.md` — "Workflow", step 1
- `.claude/agents/issue-analyst.md` — the deltas bullet list

## WHAT

No code. Text edits:

1. **Supervisor step 1** — add: "In every round, tell the engineer: for each error it finds,
   list every case of the same kind (same wrong term, text or pattern) in this round's report."
   Applies to round 1 and to scoped follow-up rounds. Step 6 stays unchanged: its triggers are
   a closed list, so no round starts for this.
2. **`issue-analyst.md`** — new delta bullet: "**Same kind** — for each error you find, search
   for every case of the same kind and report them together in this report, not one per
   round. In a scoped follow-up round the search for same-kind cases may go beyond the
   changed sections: for this search it overrides \"Scoped follow-up round\" (\"check claims
   only in those sections\")." Place it after "Claims marked \"unverified\"".

## HOW / ALGORITHM / DATA

None.

## Precondition

Step 1 of the supervisor's workflow or the analyst's deltas list is missing → write one line to
`pr_info/.blocked.txt` and stop.

## TESTS

- No new tests (text only). `tests/icoder/test_repo_agents.py`,
  `tests/icoder/test_repo_skills.py` and `tests/cli/commands/test_init_deployed_paths.py` must
  stay green.
- Slow / integration tests: none.
