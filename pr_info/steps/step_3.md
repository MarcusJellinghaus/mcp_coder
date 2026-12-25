# Step 3 — `/epic_run` writes `merge = true` / `merge = false`

## LLM prompt

Read `pr_info/steps/summary.md` (design change 3) and this file. Implement step 3 only: one
edit in `.claude/skills/epic_run/SKILL.md`. Run the project's checks and the tests named
below, then commit (one commit).

## WHERE

`.claude/skills/epic_run/SKILL.md`, section "`run.toml`", bullet "Writes:".

## WHAT

No code. "merge on / off → `merge`" → "merge on / off → `merge = true` / `merge = false`
(TOML booleans, never `\"on\"` / `\"off\"`)".

Unchanged: the other "→ `merge` in `run.toml`" mentions (they point to this rule), config
`epic_run.merge`, the journal lines, the `status.md` header (`on` / `off`), and the chat
wording "merge on / off".

## HOW / ALGORITHM / DATA

None. `run.toml` field `merge` is a bool (`docs/hub/watch-contract.md`, "`run.toml`").

## Precondition

The "Writes:" bullet no longer contains "merge on / off → `merge`" → write one line to
`pr_info/.blocked.txt` and stop.

## TESTS

- No new tests (text only). `tests/icoder/test_repo_skills.py` and
  `tests/cli/commands/test_init_deployed_paths.py` must stay green.
- Slow / integration tests: none.
