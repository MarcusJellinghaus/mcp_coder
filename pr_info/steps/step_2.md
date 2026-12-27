# Step 2 — Fix the `could not list checks` action in the `check_branch_status` skill

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`).
Replace one table cell in `.claude/skills/check_branch_status/SKILL.md`, copying the new
text verbatim. Add no `docs/…` path or link. Run the checks the project's rules require,
then commit this step as one commit.

## WHERE

`.claude/skills/check_branch_status/SKILL.md`: the recommendations table, row
`` `mergeable_state=unstable — could not list checks: …` ``.

## WHAT

No functions. One text edit.

**Precondition:** the old cell text below is found in the file. If not, write one line to
`pr_info/.blocked.txt` and stop.

Old action cell:

```
Grant the token "Checks: read" / "Commit statuses: read", or wait for the rate-limit reset shown
```

New action cell (verbatim from mcp-workspace's copy of this skill):

```
Grant the token "Commit statuses: read" (fine-grained PATs cannot read check runs — on a private repo use a classic PAT with `repo` scope), replace the token if it was rejected (401), or wait for the rate-limit reset shown
```

The resulting row:

```
| `mergeable_state=unstable — could not list checks: …` | Grant the token "Commit statuses: read" (fine-grained PATs cannot read check runs — on a private repo use a classic PAT with `repo` scope), replace the token if it was rejected (401), or wait for the rate-limit reset shown |
```

## HOW

Plain Markdown edit. No integration points.

## ALGORITHM

None.

## DATA

None.

## TESTS

- No new or changed test (the issue rules them out).
- Existing test that guards deployed skills: `tests/cli/commands/test_init_deployed_paths.py`
  (rejects `docs/…` paths in deployed skills).
- Slow or integration tests: none.
