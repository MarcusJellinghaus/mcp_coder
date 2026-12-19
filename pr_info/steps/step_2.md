# Step 2 — Repo flag `issue_conversation` and the coordinator gate

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_2.md`) only.
Write the tests first, then the code. Run the project's checks for the changed modules. One commit.

## Goal

`issue_conversation` (bool, default off) under `[coordinator.repos.<name>]`. With it off, the
coordinator skips issues at `status-11:issue-analysis-bot` and logs one WARNING per repo that
names them and the recovery.

## WHERE

- `src/mcp_coder/utils/user_config_schema.py`
- `src/mcp_coder/utils/repo_config.py` (`load_repo_config`)
- `src/mcp_coder/workflows/coordinator/cycle.py`
- Tests: `tests/utils/test_user_config_schema.py`, `tests/utils/test_repo_config.py`,
  new `tests/workflows/coordinator/test_cycle_issue_conversation.py`,
  `tests/cli/commands/coordinator/test_commands_dispatch_order.py`

## WHAT

```python
# user_config_schema.py, section "coordinator.repos.*"
"issue_conversation": FieldDef(bool),

# repo_config.load_repo_config: request (section, "issue_conversation", None) and return
"issue_conversation": config[(section, "issue_conversation")] is True,

# cycle.py
def _drop_issue_conversation(
    repo_name: str, issues: list[IssueData], enabled: bool
) -> list[IssueData]:
    """Return ``issues`` without those at the analyse-issue label when ``enabled`` is False."""
```

## ALGORITHM

```
if enabled: return issues
label = DISPATCH_OF_STEP["analyse-issue"]
held = [issue["number"] for issue in issues if label in issue["labels"]]
if held: logger.warning(one line: count, repo_name, label, "issue_conversation is off",
         recovery "mcp-coder gh-tool set-status status-01:created", "#1, #2")
return [issue for issue in issues if label not in issue["labels"]]
```

## HOW

- In `_collect_work`, call it once, right after the `try/except/else` that sets
  `eligible_issues` (so cache, PR-health re-filter and direct fetch are all covered), before
  `park_issues`:
  `eligible_issues = _drop_issue_conversation(repo_name, eligible_issues, repo_config.get("issue_conversation") is True)`.
  Use `.get(...)`: many tests mock `load_repo_config` with dicts that lack the key, and
  `validated_config` stays `dict[str, str]`.
- Import `DISPATCH_OF_STEP` next to the existing `WORKFLOW_MAPPING` import.
- Update the `load_repo_config` docstring (the new key, default False).

## Tests (write first)

- `test_user_config_schema.py`: `issue_conversation = true` parses as `True`; a string value
  raises `ValueError` (copy the `auto_review_plan` tests).
- `test_repo_config.py`: `load_repo_config` returns `issue_conversation` True when set,
  False when missing. Add `(section, "issue_conversation"): None` to the existing mocked
  `get_config_values` dicts that would otherwise raise `KeyError`.
- New `test_cycle_issue_conversation.py` (unit tests of `_drop_issue_conversation`):
  enabled → unchanged list, no log; disabled → `status-11` issues removed, others kept in order,
  one WARNING naming repo, issue numbers and `set-status status-01:created`; disabled without
  `status-11` issues → no log.
- `test_commands_dispatch_order.py`: one `_collect_work` test — a repo whose `_repo_config`
  has no flag returns no `status-11` issue; with `"issue_conversation": True` it is returned.

## DATA

`load_repo_config` dict gains `"issue_conversation": bool`. `_drop_issue_conversation` returns
a new list; input dicts are not mutated.
