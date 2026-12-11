# Decisions — #1724 plan update after the live test

Discussed with the user on 2026-12-11.

1. **Live-test outcome `redirect-fallback`.** (a) no prompt and (c) `TaskStop` ends the
   process passed; (b) the result line reaching the agent failed. The user had the outcome
   posted on #1724 ("go ahead with all three").
2. **Switch to the redirect fallback** of the issue's Decisions: the hook allows exactly
   `mcp-coder gh-tool merge-pr <N> > .scratch/merge_pr_<N>.log 2>&1`; the operator reads the
   log with `read_file`. Done as a new step 3 that changes the committed steps 1 and 2; the
   old steps 3 and 4 become 4 and 5.
3. **Exactly one Bash call** in the operator's `merge <N>` — it launched the command twice
   in the live test.
4. **No live-test gate** in the plan any more: step 4 (formerly 3) has no precondition.
5. **Resume:** issue back to `status-05:plan-ready` after this plan update.
