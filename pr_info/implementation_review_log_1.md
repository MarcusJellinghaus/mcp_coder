# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

src/mcp_coder/hub/core/tasks.py:56 — medium — Fence detection only looks at the start of the line after stripping indentation and `>`, so a fence opened on a list-item line (`- ```bash` or `1. ```sh`) is not seen as an opener. Its closing ```` ``` ```` is then treated as an opener, and every task after it is dropped. A probe confirmed it: ``count_tasks("- ```bash\n  echo\n  ```\n- [ ] a\n- [ ] b\n")`` returns `None`, but GitHub renders 2 open tasks. Fix: also look for a fence on the text after a list marker, and add a table test for it.
src/mcp_coder/hub/core/columns/tasks.py:63 — low — `_none` is a third copy of the same no-background helper already in `columns/basic.py:29` and `columns/pr.py:50` (DRY). Reuse one of them instead of adding another.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/tasks.py (~line 56), make fence detection also recognise a code fence (three backticks or three tildes) that opens right after a list marker, such as a bullet '- ' / '* ' / '+ ' or an ordered marker like '1. ' / '1) '. Strip any leading list marker after removing indentation and '>' and before checking for the fence. With that change, the input from the review (a bullet item that opens a bash fence, an indented echo line, an indented closing fence, then the task lines '- [ ] a' and '- [ ] b') must count 2 open tasks of 2 total instead of returning None. Add table-test cases for a fence on a bullet item and a fence on an ordered-list item.
- In src/mcp_coder/hub/core/columns/tasks.py (~line 63), remove the local _none no-background helper and reuse the existing one from columns/basic.py or columns/pr.py. If neither imports cleanly, move one shared copy into a common columns module and have all three column modules use it.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`src/mcp_coder/hub/core/tasks.py:54` — medium — HTML comments are removed before fences are tracked, so a `<!--` inside a fenced code block acts as a real comment. That breaks the issue's rule to skip fences and render as GitHub does. A probe confirmed it: `- [ ] a` + an html fence containing an unclosed `<!-- template start` + `- [ ] b` / `- [ ] c` after the fence returns `TaskCount(1, 1, ('a',))`, but GitHub renders 3 open tasks. The rest of the body is dropped silently. Fix: track fences first and strip comments only from text outside fences, then add a table test for it. The docstring currently lists this as an "accepted edge case", but the issue never accepted it.
`src/mcp_coder/hub/core/tasks.py:10` — low — A mid-line `<!--` that is closed by a later `-->` is removed across lines and paragraphs, even inside inline code. A probe confirmed it: ``- [ ] strip `<!--` markers`` … ``- [ ] map `-->` arrows`` (4 tasks) gives `TaskCount(1, 1, ('strip `` arrows',))`, so 3 tasks are lost and the tooltip text is garbled. GitHub never lets an inline comment cross a blank line or a code span.

**Decisions**:

tasks

- In src/mcp_coder/hub/core/tasks.py (~line 54), track code fences before removing HTML comments, and remove comments only from text outside fences. A '<!--' inside a fenced block must stay literal text. For example, '- [ ] a', then an html fence holding an unclosed '<!-- template start', then '- [ ] b' and '- [ ] c' after the fence must count 3 open tasks. Add a table test for this case, and delete the 'accepted edge case' wording about it from the docstring.
- In src/mcp_coder/hub/core/tasks.py (~line 10), limit HTML comment removal the way GitHub renders it. A '<!--' or '-->' inside an inline code span (backticks) must not start or end a comment. An inline comment that opens mid-line must not run across a blank line. For example, four tasks where one contains '<!--' in backticks and a later one contains '-->' in backticks must count 4 tasks, with their text kept intact. Add a table test for this case.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
