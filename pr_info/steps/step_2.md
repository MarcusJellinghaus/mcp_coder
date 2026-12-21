# Step 2 — `toolkit-interface.md`: empty `check_instructions.unattended` fragment

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`:
> edit only `docs/architecture/toolkit-interface.md`, the
> `check_instructions.unattended` bullet, to the target text below. Docs only —
> one commit.

## WHERE

`docs/architecture/toolkit-interface.md`, section `### Prompt slots and fragments`.

## WHAT

One bullet rewritten; no functions, no code.

## Precondition

The bullet still ends "It is empty otherwise, and when the provider dropped the
Bash grants." If it does not, write one line to `pr_info/.blocked.txt` and stop.

## HOW — target text

Replace the `check_instructions.unattended` bullet with:

```markdown
- `check_instructions.unattended` fills the regression-fix prompt's test-filter
  line when the active rebase binding (`rebase` for `mcp-coder rebase`,
  `rebase_automated` for the review and fix_conflict rebase fallback) requests
  `test@unattended` — both do by default. It is empty otherwise, when the
  provider dropped the Bash grants, and when the toolkit's fragment is empty
  (e.g. an invalid `external-markers` in mcp-tools-py; `external-markers = []`
  still gives a non-empty fragment).
```

General wording only — don't list command-toolkit cases; "the toolkit's
fragment is empty" already covers them.

## ALGORITHM

```
find the check_instructions.unattended bullet
replace it with the target text
read it back
```

## DATA

None. Tests: not applicable (docs only; no test reads this content).

## Commit

`docs(toolkit-interface): unattended fragment empty when toolkit's is`
