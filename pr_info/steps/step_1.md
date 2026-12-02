# Step 1 — Analysis log moves to `.scratch/logs/` and is kept

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly. Use MCP
> tools only. This step edits Markdown only: no new tests. The existing tests guard the
> deployed text. Run the checks listed in the summary, then make one commit.

## WHERE

- `.claude/skills/issue_analyse_supervisor/SKILL.md`: Setup step 5, Finalize, "Analysis Log
  Format".
- `.claude/CLAUDE.md`: the "No session scratchpad" paragraph.

## WHAT

### `issue_analyse_supervisor/SKILL.md`

1. **Setup step 5 (Log):** replace the whole bullet. New content:
   - Log file: `.scratch/logs/issue_analyse_supervisor/<key>_<date>.md`.
     - `<key>` is the issue number.
     - `<date>` is `YYYY-MM-DD`.
     - Step 2 adds the other-repo form of `<key>`; don't add it here.
   - If the file exists (same-day re-run), read it, count its `# Run ` headers and append
     `# Run <n+1>`. Otherwise create it with `# Run 1`.
   - This run's `## Round` blocks go under its own `# Run <n>` header.
   - The log is kept: never delete it, nor any other file under `.scratch/logs/`.
   - It is private: `.scratch/` is gitignored, so it is never committed.
2. **Finalize:** delete the bullet "On success, **delete `pr_info/issue_analysis_log_<issue>.md`** …".
   Replace it with nothing; the log is kept.
3. **Analysis Log Format:** show the `# Run {n} — {date}` header above the existing
   `## Round {r} — {date}` block.

### `.claude/CLAUDE.md`

In "No session scratchpad", replace the last sentence ("The user deletes `.scratch/` and
leftover `pr_info/issue_analysis_log_*.md` by hand, …") with two sentences:

- The user deletes `.scratch/` by hand, when no session runs in this folder.
- Exception to the clean-up: `.scratch/logs/` (analysis logs, `/epic_run` journals) is kept.
  No session deletes anything there.

## HOW

- Edit with `edit_file`.
- `.claude/CLAUDE.md` is not a protected file.
- Afterwards, `search_files(pattern="issue_analysis_log")` over the repo must find no match
  outside `pr_info/steps/`.

## ALGORITHM (the supervisor's new log rule, as prose in the skill)

```
path = .scratch/logs/issue_analyse_supervisor/<key>_<date>.md
if path exists:  n = count("# Run ") in file + 1; append "# Run n"
else:            create file with "# Run 1"
each round:      append "## Round r — date" block
finalize:        append "## Final Status"; never delete the file
```

## DATA

None (Markdown only).

## Precondition

Setup step 5 and the Finalize bullet still name `pr_info/issue_analysis_log_<issue>.md`.
Otherwise write one line to `pr_info/.blocked.txt` and stop.

## Commit

`refactor(skills): keep issue analysis logs under .scratch/logs`
