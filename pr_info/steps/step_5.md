# Step 5 — Analysis: three levels for adjacent findings

## LLM prompt

Read `pr_info/steps/summary.md` (design change 5, "Decision taken") and this file. Implement
step 5 only: edit `.claude/skills/issue_analyse_supervisor/SKILL.md` (workflow steps 3 and 6,
triage table). Run the project's checks and the tests named below, then commit (one commit).

## WHERE

`.claude/skills/issue_analyse_supervisor/SKILL.md`

## WHAT

No code. Text edits:

1. **Step 3, "Adjacent"** — replace "Adjacent: everything else → one question to the user: …"
   with three levels (in-scope triage unchanged):
   - **tiny** (the planner or implementer will see and solve it anyway) → leave it out of the
     issue;
   - **small but easy to miss** (one obvious right result, even if it changes what the user
     sees) → one line in the issue, next to the text it concerns, saying what is wrong, not
     how to fix it; no question, no extra round;
   - **big** (clearly enlarges the issue) or several sensible outcomes → one question to the
     user: drop (default), note under "Out of scope", or separate issue — the existing text,
     including the separate-issue logging, stays.
2. **Step 6** — the scope-change trigger's note "(an adjacent finding noted under \"Out of
   scope\" is not a scope change)" → "(an adjacent finding noted under \"Out of scope\", or a
   small one added as one line, is not a scope change)".
3. **Triage table** — add to the Autonomous column: "Small adjacent findings (step 3): one line,
   no question". The Escalate row "Feature scope changes" stays for big ones. The "Escalation"
   paragraph stays (unsure whether small or big → ask).

## HOW / ALGORITHM / DATA

```
adjacent finding:
  tiny  -> nothing
  small -> one-line brief item for issue-updater (what is wrong)
  big / several outcomes -> question (drop / Out of scope / separate issue)
```

## Precondition

Step 3's "Adjacent" text or step 6's scope-change note is missing → write one line to
`pr_info/.blocked.txt` and stop.

## TESTS

- No new tests (text only). `tests/icoder/test_repo_skills.py` and
  `tests/cli/commands/test_init_deployed_paths.py` must stay green.
- Slow / integration tests: none.
