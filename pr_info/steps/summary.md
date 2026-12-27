# Summary — #1446 docs(github.md): settle the fine-grained PAT "unconfirmed" points

## Goal

Docs-only change. GitHub's REST docs settle points that `docs/repository-setup/github.md`
still marks as unconfirmed:

- The auto-delete branches row (`delete_branch_on_merge`) needs **Contents: Read and
  write**, not Administration.
- Fine-grained PATs have **no Checks permission**. On a private repo, listing check runs
  needs a classic PAT with `repo` scope.

`.claude/skills/check_branch_status/SKILL.md` tells users to grant "Checks: read", which
doesn't exist. Its action cell gets the text from mcp-workspace's copy of the same skill.

## Architectural / design changes

None. No source, config or test change: only documentation and one skill file change.
The user-facing texts quoted in the docs come from mcp-workspace and match its
origin/main exactly:

- `src/mcp_workspace/github_operations/verification.py`:
  `not accessible — token lacks Contents: Read and write`
- `src/mcp_workspace/github_operations/pr_checks_mixin.py`:
  `token lacks permission (Commit statuses: read; fine-grained PATs cannot read check runs)`
  and `token rejected (401)`, each shown after `could not list checks: `

## Files modified

| File | Step | Change |
|---|---|---|
| `docs/repository-setup/github.md` | 1 | Administration and Contents rows, permission-header paragraph, shorter "Unconfirmed" list, Check runs limitation paragraph |
| `.claude/skills/check_branch_status/SKILL.md` | 2 | Action cell of the `could not list checks` row |

No files or folders are created (apart from these plan files).

## Constraints (from the issue)

- The permission table and the "Unconfirmed, worth testing…" list sit inside numbered
  item 1: keep their 3-space indent.
- Keep the sentence saying that `verify` does not test write access.
- Don't touch the workflow YAML in `github.md` (`test_define_labels_actions.py` compares
  it with generator output).
- No `docs/…` path or link in the skill row: the skill is deployed to other repos and
  `test_init_deployed_paths.py` rejects such paths.
- No source change and no new test.

## Steps

1. `step_1.md`: update `docs/repository-setup/github.md`.
2. `step_2.md`: update the `check_branch_status` skill row.
