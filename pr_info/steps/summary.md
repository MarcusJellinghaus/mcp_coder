# Issue #2029: references to issues of other repos in analyse-issue

## Problem

`issue_refs` reads "`repo` #196" as issue 196 of the current repo. A missing issue logs
`ERROR` (build UNSTABLE); an existing one reaches the LLM as unrelated context without any
message.

## Goal

- Both LLM sessions are told how to write references to issues of other repos, so the
  supervisor can reject wrong ones.
- The drafter is told that a linked issue may be unrelated.
- A reference to a missing issue no longer turns a good build UNSTABLE.

## Design changes

No new modules, classes or functions in production code, and no change to the data flow.

| Area | Change |
|---|---|
| Shared prompt rule | The reference-writing rule joins `_LAYOUT_RULES` in `llm.py`, which both first prompts already receive. |
| Drafter prompt | Drafter-only instructions in `prompts.md`; the reference format is not repeated there. |
| Linked-issue read | `read_linked_issues` uses `IssueManager.find_issue`, which returns `None` for a missing issue without logging an error. |
| Tests | Linked-issue tests move to their own file (file-size limit), with shared fixtures in a `conftest.py`. |

Unchanged on purpose:

- `issue_refs` (no repo-name heuristic).
- `claim_issue`, `write_body` and `definition.py` keep `get_issue_or_raise`: a missing issue
  is a real error there.
- Security rules: same-repo issues only, trusted linked bodies only, trusted comments only,
  no comments of linked issues.
- All other failures and warnings, and the summary comment.

## Files

Created:

- `tests/workflows/analyse_issue/conftest.py`
- `tests/workflows/analyse_issue/_helpers.py`
- `tests/workflows/analyse_issue/test_linked_issues.py`

Modified:

- `src/mcp_coder/workflows/analyse_issue/steps.py`
- `src/mcp_coder/workflows/analyse_issue/llm.py`
- `src/mcp_coder/prompts/prompts.md`
- `tests/workflows/analyse_issue/test_steps.py`
- `tests/workflows/analyse_issue/test_llm.py`
- `docs/processes-prompts/processes/11-automated-issue-analysis.md`

No `.large-files-allowlist` entry, no dependency or version pin change.

## Steps

1. [Move the linked-issue tests](step_1.md): pure move.
2. [Read linked issues with `find_issue`](step_2.md): code, tests, docs.
3. [Add the reference rule](step_3.md): prompts, tests, docs.
