# review-implementation review log 1

## Round 1 — 2026-12-19

**Findings**:

`src/mcp_coder/workflows/analyse_issue/body.py:45` — medium — `_QUESTION_RE` (`^\d+\. `) only counts numbered lines that are not indented. A draft that writes its questions as `- ...` bullets, indented `1. ` items or `1)` items passes the 5-question check, which the issue requires Python to enforce. `open_question_count` then gives the wrong "Open questions left" number in the summary comment. Count every list item under `## Open questions` except `**Answer:**` lines, and add a test with 6 bullet questions.

`src/mcp_coder/workflows/analyse_issue/llm.py:365` — low — `questions_left_out` is computed from the question count before the final turn plus `len(points)`, not from the final draft. Duplicate or merged points are reported as "left out" when they weren't. The prompt also says "keep existing questions", which contradicts the issue's "keep the five most important questions".

`src/mcp_coder/workflows/analyse_issue/core.py:98` — low — `comments_read=len(comments)` reports every comment on the issue, including the bot's own and those handled in earlier runs. It should report the comments read in this run, i.e. those after the last-read marker.

`src/mcp_coder/workflows/analyse_issue/core.py:49` — low — `_checkout_changed` only treats a failed status read as "could not be checked". If the branch or HEAD read fails both before and after (both `None`), the run reports the checkout as unchanged. The plan says any failed read counts as "could not be checked".

`src/mcp_coder/workflows/analyse_issue/body.py:44` — low — `_SENTENCE_END_RE` treats abbreviations such as "e.g. " and "i.e. " as sentence ends. A valid 3-sentence summary can trigger repair turns and end at `status-11f`.

**Decisions**:

tasks

- In src/mcp_coder/workflows/analyse_issue/body.py:45, change the open-question counting so it counts every list item under `## Open questions`: `-`/`*` bullets, numbered items with `.` or `)`, and indented items. Exclude `**Answer:**` lines. Make the 5-question check and `open_question_count` both use this counter. Add tests: a draft with 6 bullet questions fails the check, and drafts with indented or `1)` items are counted correctly.
- In src/mcp_coder/workflows/analyse_issue/llm.py:365, compute `questions_left_out` from the final draft's question count, using the shared counter, instead of the pre-turn count plus `len(points)`. Change the prompt from 'keep existing questions' to 'keep the five most important questions' to match the issue. Add or adjust a test where duplicate points must not be reported as left out.
- In src/mcp_coder/workflows/analyse_issue/core.py:98, set `comments_read` to the number of comments read in this run (those after the last-read marker), not `len(comments)` of every comment on the issue. Add or adjust a test that covers an issue with earlier, already-read comments.
- In src/mcp_coder/workflows/analyse_issue/core.py:49, make `_checkout_changed` treat any failed read (branch, HEAD or status, before or after, including both being `None`) as 'could not be checked', as the plan says. Add a test where the branch/HEAD reads return `None` both before and after.
- In src/mcp_coder/workflows/analyse_issue/body.py:44, make `_SENTENCE_END_RE`, or the sentence counter that uses it, skip common abbreviations such as 'e.g.' and 'i.e.' so they are not counted as sentence ends. Add a test showing that a 3-sentence summary containing 'e.g.' and 'i.e.' passes.

**Changes**:

applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-19

**Findings**:

src/mcp_coder/workflows/analyse_issue/steps.py:423 — low — Every `AnalysisError` becomes the fixed text "The draft did not meet the layout rules after the repairs", including an unparseable supervisor verdict and a turn that leaves no session ID (`llm.py` `_verdict` / `_turn`). The failure comment, and the "layout problem" cause listed in the docs, then point the user at the wrong thing. Use a separate fixed text for each cause, or a neutral one.
src/mcp_coder/workflows/analyse_issue/steps.py:333 — low — `get_issue_or_raise` also accepts pull request numbers, so a `#N` in the body that names a PR is read and its body is passed to the LLM as a "linked issue". The issue limits linked items to issues. Skip PRs and list them as not read, e.g. by using a read that rejects PRs or by checking the PR field.

**Decisions**:

tasks

- In src/mcp_coder/workflows/analyse_issue/steps.py:423, stop mapping every `AnalysisError` to 'The draft did not meet the layout rules after the repairs'. Give each cause its own fixed text: layout repairs exhausted, an unparseable supervisor verdict (`llm.py` `_verdict`), and a turn that left no session ID (`llm.py` `_turn`). Carry the cause on the exception, e.g. as an attribute or subclass, and pick the comment text from it. Update the docs' cause list to match. Add a test for each cause's failure comment.
- In src/mcp_coder/workflows/analyse_issue/steps.py:333, skip `#N` references that resolve to pull requests: check the PR field on the result of `get_issue_or_raise`, or use a read that rejects PRs. Do not pass PR bodies to the LLM as linked issues, and list skipped PRs as not read. Add a test where a body reference names a PR and is skipped and reported.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-19

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
