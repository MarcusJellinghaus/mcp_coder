# Step 8 — `/issue_approve` skill refuses `ignore_status` issues

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md`: the
`/issue_approve` skill stops for an issue carrying `Epic` or `Overview`, a test keeps
those names equal to `labels.json`, and the issue-discussion process doc says so.
Test first, then the text. One commit.

## WHERE
- `.claude/skills/issue_approve/SKILL.md` (step 3 "Promote")
- `tests/config/test_issue_approve_skill_table.py`
- `docs/processes-prompts/processes/01-issue-discussion.md` (line 15)

## WHAT
No code. Skill text in step 3, as the first bullet (before "More than one status label"):
```
- Issue carries `Epic` or `Overview` (any case) → don't promote; report
  "not approved: label <name> replaces the status". These labels mirror
  `"ignore_status": true` in mcp-coder's `labels.json` (a test keeps them equal).
```
Rewrite the bullet "Ignore labels (`blocked`, `wait`, `Overview`, …) never change the
target." to: "Other ignore labels (`blocked`, `wait`, …) never change the target."

## HOW
- Test: extract the backticked names from the line starting with
  `- Issue carries` and compare with `get_ignore_status_label_names(bundled)` as sets.
- `01-issue-discussion.md`: "Ignore labels (`blocked`, `wait`, …) don't park: approval
  still sets `status-02`." → add: "`Epic` and `Overview` refuse approval: their status
  label is ignored."

## ALGORITHM
```
line = next(l for l in SKILL text lines if l.strip().startswith("- Issue carries"))
names = re.findall(r"`([^`]+)`", line)
assert set(names) == set(get_ignore_status_label_names(load_labels_config(...)))
```

## DATA
—

## Tests (write first)
- `test_ignore_status_names_equal_labels_json` in `test_issue_approve_skill_table.py`.
- Existing table tests still pass.
