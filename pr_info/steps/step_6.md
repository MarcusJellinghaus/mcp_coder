# Step 6 — Document the exception in `python.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_6.md` only.
> Add one line to `.claude/knowledge_base/python.md`. Commit once.

## WHERE

`.claude/knowledge_base/python.md`, bullet "**Tests for optional resources should skip, not
fake.**" (section with the Python rules).

## WHAT

Append one sentence to that bullet (or one sub-bullet directly under it), e.g.:

```markdown
  Exception: each external test group has one credential check test
  (`test_<group>_configured`) that fails instead of skipping, naming what is missing, so a
  scheduled run of the group cannot pass by skipping everything.
```

## HOW / ALGORITHM / DATA

No code. Keep the wording to one line/sentence; do not touch other rules.

## Tests

None (documentation only).
