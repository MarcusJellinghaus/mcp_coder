# Step 3: tell the LLM how to reference issues of other repos

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`, then implement step 3 only,
> tests first.

## WHERE

- `tests/workflows/analyse_issue/test_llm.py`
- `src/mcp_coder/workflows/analyse_issue/llm.py` (`_LAYOUT_RULES`)
- `src/mcp_coder/prompts/prompts.md` (section `Issue Analysis Drafter`)
- `docs/processes-prompts/processes/11-automated-issue-analysis.md`

## WHAT

Text changes only; no function or signature changes.

## HOW

Append to `_LAYOUT_RULES` (both first prompts already include it). The rule must say:

- A bare `#N` is only for issues of this repository.
- An issue of another repository is written `owner/repo#N`, with the prefix on every number
  in a list, in one piece: no formatting such as backticks or bold ends between the
  repository name and `#`.
- Never a repository name followed by a bare `#N`, and no link whose text is a bare `#N`
  for another repository.
- Never invent an owner. Owner not known: write "issue N of `repo`" without `#`.
- The drafter may take the owner from its list of reference projects; an owner that does not
  appear in the issue text is not an error by itself.

Add to the drafter section of `prompts.md`, briefly (the file is close to the size limit),
without repeating the format:

- Look up an unknown owner in the text or with `get_reference_projects`.
- In every run, correct wrong references in all carried-over text, except the text under
  "Original idea" (the program keeps it byte for byte).
- A linked issue may be unrelated when the text means another repository; then ignore it.

Constraints:

- No line of the prompt section may start with `#`.
- Keep the exact sentence "Do not call `github_issue_view`".
- `issue_refs` and the supervisor section of `prompts.md` stay unchanged.

## ALGORITHM

None.

## DATA

Unchanged.

## TESTS

In `test_llm.py`, one assertion (`` "`owner/repo#N`" `` in the first prompt) added to each of:

- `test_drafter_prompt_has_data_fences_and_no_issue_view_call`
- `test_supervisor_first_prompt_carries_data_rules_and_draft`

Slow or integration tests: none.

## Docs

In `11-automated-issue-analysis.md`, "How a run works": add one or two sentences saying that
the LLM writes issues of other repos as `owner/repo#N` (not read as linked issues) and
ignores a linked issue that is unrelated because the text means another repo.
