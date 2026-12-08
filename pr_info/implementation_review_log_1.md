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
