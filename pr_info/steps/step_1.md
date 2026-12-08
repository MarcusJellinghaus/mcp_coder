# Step 1 — Producer side: analyst report, updater report, analysis check list

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly.
> Edit only the three Markdown files named under WHERE. Prompt text only — no Python, no new
> tests. Keep #1558's merged text in these files. Keep the new text deploy-neutral (see the
> summary's "Constraints"). Run the checks under "Checks". The result is one commit.

## WHERE

- `.claude/agents/issue-analyst.md` — the `## Report` section (end of file)
- `.claude/agents/issue-updater.md` — the last bullet, `**Report**`
- `.claude/skills/issue_analyse/SKILL.md` — the `**Focus on:**` list (end of file)

## WHAT

No functions or signatures: the "interfaces" are report sections that the supervisor reads in
step 2.

### A. `issue-analyst.md` — replace the `## Report` section with this text

```markdown
## Report

Return, in this order (write "none" for an empty section). Each item goes in one section only.

Tag every finding **factual fix** (the issue text is wrong or stale), **design question**
(several valid answers that change behaviour) or **constraint** (a gotcha the planner needs).
A factual fix that invalidates a decision is a design question. Every design question carries a
**recommended default** with a one-line reason: KISS, follows an existing structure, or a
decision already in the issue or epic.

1. **Blocks planning** — design, scope and blocker items a planner could not settle from the
   code: open design questions that change behaviour, ambiguous requirements only the user can
   answer, a missing blocker or dependency, scope.
2. **Claim check** — each claim that is wrong or stale: claim → what the code shows (path,
   symbol). Also each claim marked "unverified" in your scope: confirmed, or wrong → what
   the code shows.
3. **Questions** — open questions a planner could settle from the code, with options (A/B/C)
   where possible.
4. **Feasibility concerns**
5. **Implementation ideas**
6. **Constraints** — non-obvious gotchas and their reason.
7. **Verdict** — "no new findings" when every section before it is "none".
```

### B. `issue-updater.md` — extend the `**Report**` bullet

Append this text to the end of the existing `**Report**` bullet (keep the bullet's current text):

```markdown
  Also report, under the heading **Differs from your brief**, every place where you wrote
  something other than your brief, and why — or "none".
```

### C. `issue_analyse/SKILL.md` — append three bullets to `**Focus on:**`

```markdown
- New dependency for its own implement run: if the issue adds a package, extra or system
  library that its own tests need on CI or build executors, report a dependency finding
  ("needs a dependency its own implement run lacks").
- Timing assertions: a test with a time bound asserts it only in serial runs (not inside
  parallel workers), and without coverage instrumentation or with headroom for it; its
  functional checks always run.
- Sibling code named in the text: each symbol, column or module the issue uses from an
  **open** sibling issue makes that sibling a native blocker ("Blocked by"), not just a
  mention. From a merged sibling, check that its code is on the base branch.
```

## HOW

- Use `mcp__mcp-workspace__edit_file` with the current text as `old_string`.
- Precondition: the `## Report` section of `issue-analyst.md` (six numbered items, ending with
  `**Verdict**`), the `**Report**` bullet of `issue-updater.md` and the `**Focus on:**` list of
  `issue_analyse/SKILL.md` exist. If one is missing, write one line to `pr_info/.blocked.txt`
  and stop.
- Do not touch frontmatter, other sections or other files.

## ALGORITHM

```
for each of A, B, C:
    read file; locate anchor section
    replace (A) / append to (B, C) with the text above
re-read each file; confirm no Python tool names, no `.py`, no unqualified docs/ or tools/ path
run checks
```

## DATA

- Analyst report: 7 ordered sections; tags per finding; default + reason per design question.
- Updater report: existing fields plus "Differs from your brief" (list or "none").

## Tests (TDD)

No new tests. The issue states that no test pins report wording, and a wording test would freeze
prompt text. The existing guards apply to the changed files:
`tests/cli/commands/test_init_deployed_neutral.py` and
`tests/cli/commands/test_init_deployed_paths.py`.

## Checks

- `mcp__mcp-tools-py__run_pytest_check` with
  `extra_args=["-n", "auto", "tests/cli/commands/test_init_deployed_neutral.py", "tests/cli/commands/test_init_deployed_paths.py"]`
- Fast unit suite (marker exclusion list from `.claude/CLAUDE.md`), `run_mypy_check` and
  `run_ruff_check` — all pass.
- `run_format_code` before the commit.
