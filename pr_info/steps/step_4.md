# Step 4: docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step only
(`pr_info/steps/step_4.md`). Steps 1–3 are done. Update the docs to describe
the new behaviour; state what the code does, not what changed or which issue
changed it. One commit for this step.

## WHERE

- `docs/hub/data-model.md`
- `docs/hub/data-inventory/work-groups.md`
- `docs/hub/requirements.md`
- `docs/hub/architecture.md`

## WHAT

`docs/hub/data-model.md`:

- §2 "Closed issues in the cache": the rule "a closed cached issue only
  resolves a ref's state" becomes: it resolves a ref's state and gets a group
  in `LinkIndex.closed_groups` (rules 1–4 from the summary); it is never a
  node of `components`.
- §1 `GroupKey` row and §2 "Group → rows" row: a group also holds the closed
  rows mapped to it by `closed_groups`.
- §3 Scopes and "Kept merged rows": kept merged rows (and closed session rows)
  sit in their work group by `closed_groups`; standalone only when no rule
  places them.
- The `LinkIndex` table: add `closed_groups` (closed cached issue → `GroupKey`;
  every closed cached issue; built in `build_work_groups`).
- The pipeline paragraph: the grouper reads `components`, then
  `closed_groups`, then the row's own key.
- §4.9 `members` row: open members from union-find, plus the closed rows mapped
  by `closed_groups`; closed issues that are not rows are not members.
  `header` row: unchanged choice; a group with only closed rows gets a
  label-only `#N <title>` header when the header issue is not a row.
- `collapsed` settings row: a key whose node is still in the tree is never
  pruned.

`docs/hub/data-inventory/work-groups.md`: `GroupKey` (closed rows reuse the
key of the group they join; a closed epic's rows use the epic's key) and
`members` (the "closed cached issues are never nodes" note: they are never
union-find nodes, but closed rows join a group by `closed_groups`).

`docs/hub/requirements.md` R-12: a closed issue row (kept merged or session)
stays in its work group: under its parent, else with a directly linked open
issue, else standalone; a closed epic's rows stay together under `#N <title>`.

`docs/hub/architecture.md` "Work groups" bullet: closed rows are placed by
`LinkIndex.closed_groups`, built with the registry in `links.py`.

## HOW / ALGORITHM / DATA

Docs only; no code.

## TESTS

None. Slow or integration tests: none.
