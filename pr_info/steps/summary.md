# Summary — Issue #346: Strip Claude trailers from workflow commits and PR descriptions

## Goal

Claude co-author lines, `Claude-Session:` trailers and bare session URLs end up in
workflow commits and PR descriptions. This change:

1. widens `strip_claude_footers` so it recognises them in any order, case-insensitively;
2. applies it to every path that commits or publishes LLM-written text;
3. adds the "no footers" rule to the prompts that write `pr_info/.commit_message.txt`.

Interactive commits through mcp-workspace's `git_commit` are out of scope.

## Architectural / design changes

- **One helper, more callers.** `strip_claude_footers` in
  `workflow_utils/commit_operations.py` stays the single place that knows Claude
  trailer formats. Today only `generate_commit_message_with_llm` calls it. After
  this change it is also called by:
  - `workflow_steps/commit.py::commit_changes` (prepared `.commit_message.txt`,
    used by implement steps and CI fix);
  - `workflows/implement/finalisation.py::run_finalisation` (prepared file);
  - `workflow_steps/pr_description.py::parse_pr_summary` (PR body only; used by
    create_pr and `refresh_pr_description`).

  No new modules and no new dependency directions: `workflow_steps` and
  `workflows` already import `workflow_utils.commit_operations`.
- **From "walk back until unknown line" to "trailing region".** The helper used
  to stop at the first line it didn't recognise, so an unknown trailer shielded
  every Claude line above it. Now it:
  1. finds the trailing region: the longest run at the end of the message made
     only of blank lines, Claude lines and trailer-like lines (`Key: value`, key
     without spaces);
  2. drops the Claude lines inside that region;
  3. keeps every other line exactly as written.

  Lines above the region are never touched.
- **Two module-level regexes** replace the hard-coded string comparisons:
  - `_CLAUDE_LINE` matches a 🤖 line, a Claude co-author (bare or model-named),
    `Claude-Session:`, or a bare `https://claude.ai/code/session_…` URL;
  - `_TRAILER_LIKE` matches `^[^\s:]+:(\s|$)`.
- **Empty result → existing fallbacks.** When stripping empties a prepared
  message, each caller's existing fallback chain takes over:
  - `commit_changes`: LLM generation → `FALLBACK_COMMIT_MESSAGE`;
  - finalisation: LLM generation → its default message;
  - `parse_pr_summary`: `"Pull Request"`.

  No new fallback logic.
- **Prompt rule.** The Implementation, CI Fix and Finalisation prompts get the
  same "no footers" sentence the commit-message and PR prompts already carry.

The regexes and algorithm were checked against the issue's cases in a scratch
probe (22 cases, all passing) before this plan was written.

## Files

| Path | Change |
|------|--------|
| `src/mcp_coder/workflow_utils/commit_operations.py` | modify: regexes + new `strip_claude_footers` algorithm and docstring |
| `tests/workflow_utils/test_commit_operations_parsing.py` | modify: parametrized helper cases; rewrite `test_strip_footers_case_sensitive` |
| `src/mcp_coder/workflow_steps/commit.py` | modify: strip prepared message in `commit_changes` |
| `src/mcp_coder/workflows/implement/finalisation.py` | modify: strip prepared file content |
| `tests/workflow_steps/test_commit.py` | modify: 2 tests |
| `tests/workflows/implement/test_finalisation.py` | modify: 2 tests |
| `src/mcp_coder/workflow_steps/pr_description.py` | modify: strip body in `parse_pr_summary` |
| `tests/workflow_steps/test_pr_description.py` | modify: 2 tests |
| `src/mcp_coder/prompts/prompts.md` | modify: rule in 3 prompts |
| `tests/prompts/test_workflow_prompt_text.py` | modify: 1 parametrized test (rule present in 3 prompts) |

No files are created or deleted.

## Steps

1. Widen `strip_claude_footers` (helper and its tests).
2. Strip prepared commit messages (`commit_changes` and finalisation).
3. Strip PR bodies (`parse_pr_summary`).
4. Add the "no footers" rule to the three prompts.
