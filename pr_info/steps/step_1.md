# Step 1 — Prompt-text changes for #1558 (one commit)

Read `pr_info/steps/summary.md` first.

## LLM prompt

> Implement Step 1 of `pr_info/steps/summary.md` as described in `pr_info/steps/step_1.md`.
> Edit only the four Markdown files listed under WHERE, using the MCP file tools
> (`mcp__mcp-workspace__read_file` / `edit_file`). Insert the text blocks below verbatim, or
> with minimal wording adjustments if an anchor's surrounding text forces it. Do not renumber the
> supervisor's Workflow steps. Do not use the phrase "final round". Do not touch the triage
> table, the "Escalation" paragraph, `issue_update/SKILL.md` or `pr_info/TASK_TRACKER.md`.
> Then run the checks under "Checks", format, and commit once.

## Preconditions

- `.claude/settings.local.json` lists `mcp__mcp-workspace__search_files` under
  `permissions.allow`. If it doesn't, write one line to `pr_info/.blocked.txt` and stop: that
  file is protected, and only the user can edit it.
- Each anchor quoted below exists in its file. If an anchor is missing and no equivalent place is
  obvious, write one line to `pr_info/.blocked.txt` naming the file and anchor, and stop.

## WHERE

- `.claude/agents/issue-updater.md`
- `.claude/agents/issue-analyst.md`
- `.claude/skills/issue_analyse/SKILL.md`
- `.claude/skills/issue_analyse_supervisor/SKILL.md`

## WHAT

No functions or signatures: this step changes prompt text only. The units of change are
frontmatter `tools:` entries, bullets and Workflow sub-bullets, given below.

## HOW (integration points)

- The updater report ("changed sections, by heading") feeds the supervisor's Workflow step 1. Step
  1 passes it to the analyst, whose new "Scoped follow-up round" bullet consumes it.
- An updater failure report → supervisor Workflow step 5 "Updater failure" bullet.
- `issue_analyse` "Focus on" (the measure rule) ↔ supervisor step 3 (an unmeasured question goes
  to the next analyst; one reported as not measurable goes to the user) ↔ step 1 (passes it as a
  question to measure; the analyst measures it even outside the changed sections and reports it
  as measured or not measurable) ↔ step 6 (that question loops).
- `**Core intent**:` (Setup step 5 and the log template) is used by step 3's classification.

## ALGORITHM (updater re-check, as the prompt text expresses it)

```
fetch base: github_issue_view(body_file=.scratch/issue_body_<key>.md); header checks
draft full new body in that file; github_issue_edit(body_file=...)
re-check: github_issue_view(body_file=.scratch/issue_body_<key>_check.md); read it;
          control: search_files(pattern=P, glob=a .scratch/ file holding a planted U+FEFF)
                   must match, else the pattern is wrong -> fix it before trusting zero matches
          search_files(pattern=P, glob=the check file) -> zero matches
          P = [\ufeff\u200b-\u200d\u2060]  (one backslash before each u, as the
          tool receives it after JSON decoding; U+FEFF, U+200B to U+200D, U+2060)
if broken: one corrective write, re-check again
if still broken: keep body file, report failure + path -> supervisor stops
```

## DATA

- Updater report: issue number, new title, changed sections (headings), success. Or, on failure:
  the failure and the body file path.
- Log: `**Core intent**: {sentence}` under `# Run {n}`; `**Triage**` carries a per-finding
  in scope / adjacent tag.

## Edits

### 1. `.claude/agents/issue-updater.md`

a) Frontmatter `tools:` — add after `  - mcp__mcp-workspace__read_file`:

```
  - mcp__mcp-workspace__search_files
```

Leave the `hooks:` block unchanged.

b) Under "On top of that process:", insert these bullets before the `- **Temp files**` bullet:

```markdown
- **Base** — in the skill's step 2, also pass `body_file=.scratch/issue_body_<key>.md`
  (`<key>` as in its step 4); its header stop checks still apply. Draft from that file and
  write back with `body_file`. The rendered view is display-only — never write it back.
- **Draft** — prefer writing the full new body text over targeted old-text/new-text
  `edit_file` changes; targeted edits leave mismatched indentation and half-sentences behind.
- **Invisible characters** — in body text you write with `edit_file` / `save_file`, never type
  escape sequences for invisible characters: tool arguments are JSON, so the escape is decoded
  into the real character before the tool sees it. Refer to them by name in words instead
  (e.g. "U+FEFF"). The only exception is the `search_files` pattern of the re-check below,
  `[\ufeff\u200b-\u200d\u2060]`.
- **Re-check after every write** — fetch the body again with
  `body_file=.scratch/issue_body_<key>_check.md`, read it and confirm every change of your
  brief is there, and search it with `mcp__mcp-workspace__search_files` for invisible
  characters. The pattern is `[\ufeff\u200b-\u200d\u2060]` (U+FEFF and the
  zero-width characters U+200B to U+200D and U+2060): this exact string, with one backslash
  before each `u`, is what the tool must receive after JSON decoding of the argument. The
  visible escaped text `\ufeff` in a body is fine; only the real characters count.
- **Positive control** — before you trust zero matches, write a `.scratch/` file that holds a
  real U+FEFF (it is not body text), run the same search on it and require a match. No match →
  the pattern did not arrive as written; fix the argument and repeat. Delete the file after.
- **Failed re-check** — one corrective write, then re-check again. Still broken → stop, keep
  the body file, and report failure with its path.
```

Implementer note: the pattern and the escaped-text example above must appear in the agent file
as visible text with exactly one backslash before each `u` — no real invisible characters, no
doubled backslashes. Tool arguments may decode a lone backslash-u escape into the real
character, so after writing, read the lines back and confirm the spelling; Check 4 confirms no
real characters slipped in.

c) Replace the `- **Temp files**` bullet's text so it reads:

```markdown
- **Temp files** — remove what you wrote to `.scratch/` with `mcp__mcp-workspace__delete_this_file`,
  never `rm` — except a body file named in a failure report.
```

d) Replace the `- **Report**` bullet with:

```markdown
- **Report** the issue number, the new title, the sections you changed (by heading), and
  confirmation the edit succeeded — or the failure and the body file path.
```

### 2. `.claude/agents/issue-analyst.md`

Insert directly after the `- **Verify every factual claim** …` bullet (its two lines):

```markdown
- **Scoped follow-up round** — if your launch prompt names changed sections, check claims only
  in those sections and in text elsewhere in the issue that mentions their terms. This
  overrides "Verify every factual claim" for that round. Questions to measure named in the
  launch prompt are measured even when they lie outside those sections; report each one as
  measured (with the result) or not measurable (with the reason).
```

### 3. `.claude/skills/issue_analyse/SKILL.md`

Append to the "**Focus on:**" list, after `- Impact on existing code`:

```markdown
- Measure before deciding: a question that rests on runtime behaviour (speed, startup time,
  resource use) gets a scratch test that times every variant inside one serial run — parallel
  runs are noisy. Report what was measured; if it could not be measured, say so.
```

### 4. `.claude/skills/issue_analyse_supervisor/SKILL.md`

a) **Setup step 5 (Log):** after the bullet `- This run's `## Round` blocks go under its own `# Run <n>` header.`, insert:

```markdown
   - Under the `# Run <n>` header, write a `**Core intent**:` line once per run: one sentence
     derived from the issue's title and `## Problem` section. Ask the user only if neither
     states it. Do not pass it to the analyst.
```

b) **Workflow step 1:** in step 1's paragraph, replace

```markdown
Tell the engineer to **verify every factual claim in the issue against the code**
```

with

```markdown
In round 1 of a run, tell the engineer to **verify every factual claim in the issue against the code**
```

(the rest of that sentence stays), and append to the end of the paragraph:

```markdown
 Every later round of the run is a **scoped follow-up round**: pass the changed sections listed in `issue-updater`'s last report (headings only) and tell the engineer to check only those sections plus every place in the issue that mentions a changed term. Also pass the open runtime questions from step 3, worded as questions to measure (which variants, which behaviour), not as expected answers. Section names and open questions are not conclusions.
```

c) **Workflow step 3:** replace

```markdown
3. Triage each finding:
```

with

```markdown
3. Classify, then triage each finding:
   - **Scope first** — **in scope**: it corrects the issue's own text (a wrong claim in the issue always is), or the core intent needs it. **Adjacent**: everything else → one question to the user: drop (default), note under "Out of scope", or separate issue. A separate issue is filed by the user; log it under `## Final Status` and optionally note it under "Out of scope". In-scope findings go on to the triage below.
```

Then, after the existing `- **Escalate** …` sub-bullet, add:

```markdown
   - **Unmeasured runtime questions** — a question that rests on runtime behaviour and has no measurement is not asked: send it to the next analyst round to measure (step 1 passes it as a question to measure). If the analyst reported it as not measurable, escalate it to the user as an analytical question instead; do not send it to another analyst round.
```

d) **Workflow step 5:** append to the end of its sub-bullet list (after the "Every step or check must be doable with MCP tools …" bullet):

```markdown
   - **Supervisor-added facts** — a claim about code, tools or runtime behaviour that you add and the engineer's report does not contain (not user answers or decisions) goes in marked "unverified". The next analyst checks it (it sits in a changed section); the next updater removes the marker or fixes the fact. If the loop ends first, the marker stays for the planner.
   - **Updater failure** — if `issue-updater` reports a failed write, stop: no further round, no approval. Report the failure and the body file path to the user.
```

e) **Workflow step 6:** after "launch a fresh `issue-analyst` agent and repeat from step 1.**",
insert the sentence:

```markdown
 An unmeasured runtime question from step 3 also loops, unless the analyst already reported it as not measurable.
```

f) **Analysis Log Format:** in the code block, change

```
# Run {n} — {date}

## Round {r} — {date}
```

to

```
# Run {n} — {date}
**Core intent**: {one sentence from the title and ## Problem}

## Round {r} — {date}
```

and change the `**Triage**` line to:

```
**Triage**: {per finding: in scope / adjacent; autonomous / escalate, with brief reason}
```

## Text rules (deploy-neutral)

- No "pytest", "python", `.py`, "ruff", "mypy" or other Python tool names in the bodies. Say
  "scratch test".
- No backticked `docs/…` / `tools/…` paths. `.scratch/…` and `.claude/…` are allowed.
- No #318 / #1548 evidence in skill or agent text.

## Checks

1. Run the tests:
   `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "tests/icoder/test_repo_agents.py", "tests/cli/commands/test_init_deployed_neutral.py", "tests/cli/commands/test_init_deployed_paths.py"])`
   — all pass.
2. Run the fast unit tests, `mcp__mcp-tools-py__run_mypy_check` and
   `mcp__mcp-tools-py__run_ruff_check`, per `.claude/CLAUDE.md` — all pass.
3. `mcp__mcp-workspace__search_files` with pattern `(?i)final round` and glob `.claude/**/*.md`
   → no matches.
4. Invisible-character check with `mcp__mcp-workspace__search_files` and the pattern P from
   ALGORITHM (`[\ufeff\u200b-\u200d\u2060]` as the tool receives it; U+FEFF,
   U+200B to U+200D, U+2060):
   a) Positive control: save `.scratch/probe_1558_invisible.md` holding a real U+FEFF
      character, run the search with that file as glob → it must match. No match → the
      pattern did not arrive as written; fix the argument and repeat. Then delete the probe
      file with `mcp__mcp-workspace__delete_this_file`.
   b) Only after a) passes: run the same search once per edited file with that file's path as
      glob → zero matches in all four. Any match fails the check.
5. `mcp__mcp-tools-py__run_format_code`, then commit only the four files with
   `mcp__mcp-workspace__git_commit(paths=[…])`. Message:
   `feat(skills): scope guard, unverified supervisor facts, scoped follow-up rounds (#1558)`.
