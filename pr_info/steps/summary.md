# Summary — #1612: Reduce `is_branch_linked_to_issue` to a mapping over mcp-workspace's `check_linked_branch`

## Goal

Remove duplicated logic with no change in behaviour. `workflow_utils/branch_linkage.py`
`is_branch_linked_to_issue` does its own matching of linked branches and closing PRs. It works on
the same data that mcp-workspace's public `check_linked_branch(manager, issue_number, branch_name)
-> LinkedBranchCheck` already evaluates (mcp-workspace#457, merged). After this change the
function only maps the upstream result to mcp_coder's verdicts (`bool | None`).

## Architectural / design changes

- **New upstream dependency surface:** the `mcp_coder.mcp_workspace_github` shim also re-exports
  from `mcp_workspace.checks`:
  - `check_linked_branch` (from `mcp_workspace.checks.linked_branch`)
  - `LinkedBranchStatus` (from its defining module `mcp_workspace.checks.branch_status_rendering`)

  `LinkedBranchCheck` is **not** re-exported. Callers only read its attributes.
- **Why the shim and not `mcp_coder.checks`:** `workflow_utils` must not import `mcp_coder.checks`
  (`.importlinter` layers, `tach.toml`).
  - No `.importlinter` / `tach.toml` dependency change: the existing
    `mcp_coder.mcp_workspace_github -> mcp_workspace` ignore covers the new imports.
  - Only the stale `tach.toml` comment on the shim gets updated.
- **`is_branch_linked_to_issue` becomes a thin mapping:**
  - Signature, module name and logger name (`mcp_coder.workflow_utils.branch_linkage`) stay.
  - Log texts and levels stay.
  - Mapping, checked in this order:
    1. `state is LinkedBranchStatus.UNKNOWN` → ERROR, `None`
    2. `branch_name in linked_branches` → INFO, `True`
    3. `matching_closing_pr is not None` → INFO with the PR number, `True`
    4. otherwise → WARNING, `False`
- **Callers unchanged:**
  - `workflow_utils/label_transitions.update_workflow_label`
  - `workflows/create_pr/core.validate_branch_issue_linkage`
  - `workflow_steps/merge.resolve_merge_issue_number`
- **Known edge (accepted by the issue):** a lookup that *raises* now yields `None`, because
  upstream catches it. Production can't hit this: `get_linked_branch_and_closing_prs_or_none`
  already catches every exception.

## Files

Modified:

| File | Change |
|------|--------|
| `src/mcp_coder/mcp_workspace_github.py` | 2 imports, 2 `__all__` entries, module docstring fix |
| `src/mcp_coder/workflow_utils/branch_linkage.py` | function body replaced by the mapping; one docstring line |
| `tests/workflow_utils/test_branch_linkage.py` | the 4 tests become one parametrised test covering all 10 rows of mcp-workspace#457's table |
| `tests/test_mcp_workspace_github_smoke.py` | `__all__` count 48 → 50 |
| `tach.toml` | stale comment on the `mcp_coder.mcp_workspace_github` module |

Created: none (apart from these plan files). No new packages or modules.

Not touched:
- `.importlinter`
- caller modules and their tests
- `tests/test_mcp_workspace_github_exports.py`: it checks name groups, not the full `__all__`

## Steps

One step (`step_1.md`). The shim re-export and the mapping depend on each other: the re-export
alone would add unused exports, and the mapping can't import without it. So they form one commit.

## References

- Refactoring rules: `.claude/knowledge_base/refactoring_principles.md`. The issue explicitly allows
  the extra edits listed above.
- Upstream: `mcp_workspace/checks/linked_branch.py` (mcp-workspace#457, PR #466).
