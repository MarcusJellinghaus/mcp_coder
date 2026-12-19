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
