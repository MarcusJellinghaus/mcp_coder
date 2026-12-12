# Step 2: Work order — ranking call, picker, `blocks` column, merge-first text

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly. Edit only `.claude/skills/epic_run/SKILL.md`. Define "work order" once and make every other mention refer to it. Commit once, with the tests passing.

## WHERE

- `.claude/skills/epic_run/SKILL.md`

## WHAT

There is no test to add for this step: it changes skill prose only. The existing `tests/icoder/test_repo_skills.py` must still pass, which checks that the frontmatter still parses.

1. **Intro paragraph:**
   - "In list mode, \"sub-issues\" (children) are the listed issues and \"epic order\" is the list order." → "In list mode, \"sub-issues\" (children) are the listed issues."
   - "you work through the epic's sub-issues in epic order" → "you work through the sub-issues in work order (\"Flow\")".
2. **"Flow": replace the first bullet** ("Read the epic's sub-issues with `github_subissue_list`, `max_results` above the default.") with `Work order:`:
   - At start and on each event, one `github_subissue_list(epic, order="work", max_results=100)` call. That one call serves the work picker, the `blocks` column and the merge-first text.
   - Epic mode: its open rows in their order, then the other-repo children from the epic's text and the `add` issues, in their current order. List mode: the list order.
   - The ranking is the tool's; never compute or re-sort it yourself.
   - Rows end at the first line not starting with `#` (a `critical path:` line and a `degraded (rate limit)` line may follow). Read only the markers `[blocked by …]`, `[blocks N]`, `[critical]`, `[cycle]`, which sit between the state and the title, before any `[untrusted @login]` prefix.
3. **"Flow": other-repo bullet:** "They come in the order the text lists all children; if it lists only the other-repo ones, they come after the linked sub-issues." → "They come after the ranked sub-issues (\"Work order\")."
4. **"Flow" → List mode:**
   - "The list entries replace the `github_subissue_list` read and the other-repo children from the epic's text." → "The list entries replace the `order=\"work\"` read and the other-repo children from the epic's text."
   - Add to the "Epic-only" list: "the `blocks` column and the merge-first text (\"Status table\", \"Merging\")".
5. **"Flow" → Dependencies:** "The epic order only sets the order in which work is picked up." → "The work order only sets the order in which work is picked up."
6. **"Flow" → Work picker:** "walk the epic order, skip finished and held sub-issues, and take the first work of the highest kind:" → "skip finished and held sub-issues (the ranking doesn't know them), take the highest kind, and within it the first sub-issue in work order:". The kinds 1–3 and the branch-step override stay unchanged.
7. **"Per sub-issue" → Analysis → Early analysis:** "in epic order" → "in work order".
8. **"Status table" → Columns:** add `blocks` (epic mode only) after `status label`: `blocks N`, `critical` and `cycle`, taken from the row's markers in the work-order call. Empty for other-repo children and rows without markers.
9. **"Merging" → Ready-to-merge stop:** after the readiness state, add "merge first: unblocks #A, #B": the open rows of the same work-order call whose `[blocked by …]` marker names this issue. Leave that part out when no row names it, or when the call can't name them (a `[blocked by N open]` or `(+K not readable)` marker, or a `degraded (rate limit)` line).

## HOW

The only integration point is the MCP tool's `order` argument (mcp-workspace PR #489). No code changes.

## ALGORITHM (per event, as the text describes it)

```
rows = github_subissue_list(epic, order="work", max_results=100) until first non-"#" line
order = open rows + other-repo children + add issues (current order)
for kind in 1..3: first unfinished, unheld sub-issue in order with work of that kind
blocks column = row markers [blocks N] [critical] [cycle]
merge-first(#X) = open rows whose [blocked by …] names #X (dropped when degraded)
```

## DATA

Example row: `#1778  open  [blocked by #1777] [blocks 2] [path 3] [critical]  Title`. Example trailing lines: `critical path: #1777 → #1778 → #1780`, `degraded (rate limit)`.
