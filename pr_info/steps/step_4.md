# Step 4 — Repo dialog chore list shows the `ignore_status` label

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`: the repo
dialog's chore list shows the `ignore_status` label name for such an issue. Tests first,
then code. One commit.

## WHERE
- `src/mcp_coder/hub/core/settings_ui.py` — `_chores_value`, `ChoreIssue.status` docstring
- `tests/hub/core/test_settings_ui_repo_extras.py`

## WHAT
No new functions; `ChoreIssue.status` docstring: "The ignore_status label, else the
`status-*` label, `""` when none."

## HOW
- Import `load_label_catalogue` from `.labels` (the publish step loads it per publish too).
- Load the catalogue once per `_chores_value` call, inside the existing `try`.

## ALGORITHM
```
catalogue = load_label_catalogue()
def status_of(issue):
    ignored = catalogue.ignore_status_label(issue["labels"])
    return ignored.name if ignored is not None else get_issue_status(issue)
ChoreIssue(number, title, status_of(issue), url)
```

## DATA
`tuple[ChoreIssue, ...] | str` as before.

## Tests (write first)
- A chore issue with labels `["chores", "Epic", "status-01:created"]` → `status == "Epic"`.
- A chore issue without an ignore_status label keeps its `status-*` label (existing test still passes).
