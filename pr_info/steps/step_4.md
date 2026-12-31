# Step 4: `analyse-issue` blocks the tools

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_4.md`. Steps 1-3 are done.
> Implement step 4 only, tests first. Keep the change minimal.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/llm.py`
- `src/mcp_coder/prompts/prompts.md` (sections `Issue Analysis Drafter` and
  `Issue Analysis Supervisor`)
- `docs/processes-prompts/processes/11-automated-issue-analysis.md`
- `docs/repository-setup/claude-permissions/design-concept.md`

## WHAT

A module constant in `llm.py`; no new functions.

```python
BLOCKED_TOOLS: tuple[str, ...]  # "mcp__mcp-workspace__<tool>"
```

Tools:

- read: `github_issue_view`, `github_issue_list`, `github_search`, `github_pr_view`,
  `github_subissue_list`, `check_branch_status`
- write: `github_issue_create`, `github_issue_edit`, `github_issue_set_status`,
  `github_issue_comment`, `github_subissue_add`, `github_subissue_remove`,
  `github_issue_blocked_by_add`, `github_issue_blocked_by_remove`,
  `github_review_comment_reply`, `github_review_thread_resolve`, `github_pr_create`

`github_label_list` and `get_reference_projects` stay callable.

## HOW

- `_turn` passes `blocked_tools=BLOCKED_TOOLS` to `prompt_llm`. All turns go through it.
- Module docstring: the sessions run with the GitHub issue/PR tools blocked.
- Prompts: replace the `github_issue_view` sentences. Keep the words
  `no GitHub lookups` on one line in both sections.
  - Drafter: "Make no GitHub lookups: everything you need is in this prompt. Do not edit
    files, issues or comments."
  - Supervisor: "triage the text given to you: make no GitHub lookups (everything you
    need is in the prompt), do not read or edit files."
- Process doc (short): the tools are blocked; the limits from `summary.md`; with Copilot,
  `.claude/settings.local.json` needs at least one other exact MCP entry in
  `permissions.allow`, otherwise the run fails and the run log says why.
- `design-concept.md`: in the tier 1 mechanism and accepted-gap rows, note that
  `analyse-issue` narrows its headless sessions per run with blocked tools.

## ALGORITHM

None.

## DATA

`BLOCKED_TOOLS` is a tuple of 17 strings.

## TESTS

`tests/workflows/analyse_issue/test_llm.py`:

- every `prompt_llm` call of a run with several rounds, repairs and the final turn has
  `blocked_tools == BLOCKED_TOOLS`
- the list matches mcp-workspace exactly:

```python
names = {spec.name for spec in tool_specs(tmp_path)}
expected = {n for n in names if n.startswith("github_")} - {"github_label_list"}
expected.add("check_branch_status")
assert set(BLOCKED_TOOLS) == {f"mcp__mcp-workspace__{n}" for n in expected}
```

- replace the pinned `Do not call \`github_issue_view\`` assert: both the drafter and the
  supervisor first prompt contain `no GitHub lookups` and not `github_issue_view`

Slow/integration tests: none.
