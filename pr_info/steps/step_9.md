# Step 9 — Process documentation

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md`.
> Documentation only; follow the "Writing style" rules in `.claude/CLAUDE.md`.
> One commit for this step.

## WHERE

- `docs/processes-prompts/processes/11-automated-issue-analysis.md` — new,
  built like `14-automated-plan-review.md`.
- `docs/processes-prompts/github_Issue_Workflow_Matrix.html` — row 8b.
- `docs/processes-prompts/processes/failure-handling.md`
- `docs/processes-prompts/claude_cheat_sheet.md`

## WHAT

### Page 11 sections

1. Intro: what `mcp-coder analyse-issue <N>` does; link epic layout; run by
   hand until #1934.
2. **Labels** table (`status-11`, `11i`, `11q`, `11f`, `11f-timeout`, `11f-mcp`
   with category) and the flow diagram: `01/01b/11/11i/11q/11f* → 11i → 11q`,
   error → `11f*`.
3. **How a run works**: accepted statuses; refusal without label/comment;
   drafter + supervisor (rounds cap 3, two limit repairs); Python writes the
   body; summary comment with the hidden marker; answers by editing the body or
   commenting.
4. **Limits and side effects** (all required by the issue):
   - edits to older comments are not seen (only comments after the marker);
   - editing the body during a run → nothing written, `11q`, "please run again";
   - closing the issue or changing its status during a run → nothing changed;
   - crashes and SIGTERM are not guarded: they can still set a failure label;
   - a run by hand sets `11i` without a Jenkins build, so the hub shows "label
     is stuck" after a few minutes;
   - needs an up-to-date mcp-workspace in the tool environment; an old one
     fails with `AttributeError`;
   - with the connection down the abort cannot report itself and the issue
     stays at `11i`; running the command again works;
   - the analysis reads the current checkout; the summary says when the issue
     sets another base branch; it reports a changed checkout.
5. **Failure exits** table: the three `11f` labels, cause, recovery
   `mcp-coder analyse-issue <N>` (not `set-status status-11`: nothing picks
   that status up yet).

### Matrix row 8b

- Row label: drop "not active yet": "Automated issue analysis — analyse-issue
  (optional, run by hand)".
- Note line: "11i → 11q success; error → 11f*. Run by hand with
  `<code>mcp-coder analyse-issue &lt;N&gt;</code>`; automatic pickup comes with #1934."
  Remove the "Nothing sets these labels yet" sentence.

### failure-handling.md

- Three rows after the `14f` rows:
  `status-11f:issue-analysis-failed`, `status-11f-timeout:issue-analysis-llm-timeout`,
  `status-11f-mcp:issue-analysis-mcp-unavailable` — Stage "Automated issue
  analysis" — `[11-automated-issue-analysis.md](11-automated-issue-analysis.md#failure-exits)`.
- Under "Failure exits", after the numbered list: "Exception until #1934: for
  the `11f` labels, step 3 is `mcp-coder analyse-issue <N>`; nothing picks up
  `status-11` yet."

### Cheat sheet

- New `### Automated issue analysis` section after "Automated plan review":
  "Restart with `mcp-coder analyse-issue <N>`." plus the three-row failure table
  (Generic error, untrusted body or layout problem / LLM API timeout / MCP
  server unavailable).

## Tests

None (documentation only). The CLI reference test from step 8 must still pass.
