# Step 2 — Consumer side: supervisor skill

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md` (the analyst / updater report
> shapes it consumes), then implement `pr_info/steps/step_2.md` exactly.
> Edit only `.claude/skills/issue_analyse_supervisor/SKILL.md`. Prompt text only — no Python,
> no new tests. Keep #1558's merged text: core intent, in-scope / adjacent classification,
> scoped follow-up round, supervisor-added facts, the unmeasured-runtime trigger and the
> updater-failure stop. Write each rule once and point to it (summary: "KISS choices"). Keep the
> text deploy-neutral. Run the checks under "Checks". The result is one commit.

## WHERE

`.claude/skills/issue_analyse_supervisor/SKILL.md` — nine anchors, top to bottom:

| # | Anchor (current text) | Change |
|---|---|---|
| 0 | Setup step 2 ("Read the GitHub issue …") | one-clause pointer to step 8's `01b` re-analysis |
| 1 | "Your Role": `**Triage**` and `**Ask**` bullets | point to step 3's autonomous-default rule |
| 2 | Workflow step 2 ("Collect findings from the engineer: …") | report shape |
| 3 | Step 3: `**Autonomous**` and `**Escalate**` bullets | autonomous-default rule; missing native blocker |
| 4 | Step 5: before the `**Updater failure**` bullet | taken defaults and updater deviations |
| 5 | Step 6 (whole `**LOOP: …**` item) | one-pass rule |
| 6 | Step 8: before the "Launch the **issue-approver agent**" bullet; the "After approval to `status-02`" bullet | check before approval; `01b` re-analysis |
| 7 | "Analysis Log Format" block | `**Triage**` placeholder; new `**Updater deviations**:` line |
| 8 | Triage table and the closing `**Escalation:**` paragraph | row rename; align with step 3 |

Precondition: every anchor in the table exists. If one is missing, write one line to
`pr_info/.blocked.txt` and stop.

## WHAT

There are no functions. Use the target text below, adapted only to fit the indentation and line
wrapping of the surrounding text.

### 0. Setup step 2

Append one sentence to the end of Setup step 2 (the full rule stays in step 8; this is only a
pointer so the start check and the round-1 brief happen before the round-1 analyst launch):

```markdown
   An issue at `status-01b:analysed-awaiting-blocker` → step 8's re-analysis first (start check
   and round-1 brief), before step 1's launch.
```

### 1. "Your Role"

- `**Triage**`: keep the bullet and replace its last sentence with: "Escalate scope, design, and
  ambiguous requirements questions to the user — except a design question with a KISS /
  existing-structure default, which step 3 decides autonomously."
- `**Ask**`: "For design decisions without such a default, feature scope, and requirements
  questions — present them to the user one at a time with clear options (A/B/C) when possible."

### 2. Step 2

```markdown
2. Collect findings from the engineer in its report shape: "Blocks planning" first (design,
   scope and blocker items), then claim check, questions a planner can settle, feasibility
   concerns, implementation ideas, constraints. Each finding is tagged factual fix, design
   question or constraint; each design question carries a recommended default.
```

### 3. Step 3 (keep the "Scope first" bullet and the "Unmeasured runtime questions" bullet as they are)

```markdown
   - **Autonomous** (implementation approach, feasibility, constraints, technical observations,
     and a design question whose recommended default follows KISS or an existing structure and
     changes neither scope nor requirements): decide directly, record the decision. Log each
     default taken on the round's `**Triage**` line.
   - **Escalate** (scope changes, ambiguous requirements, breaking changes, dependency
     introductions — a missing native blocker included — and a design question without such a
     default; see the table's Escalate column): present to the user one question at a time with
     A/B/C options. The user adds a missing native blocker link (no agent has the tool); step 8
     checks it before approval.
```

### 4. Step 5: new bullet before `**Updater failure**`

```markdown
   - **Defaults and deviations** — the defaults taken in step 3 go into this round's one
     `issue-updater` launch. Read its "Differs from your brief" and log it on
     `**Updater deviations**:`; a deviation that changes a decision is a finding of this round.
```

### 5. Step 6: replace the whole item

```markdown
6. **LOOP — one-pass rule, every round of every run.** A round whose changes are factual fixes,
   constraints and defaults taken as recommended ends the loop — go to step 8. Launch a fresh
   `issue-analyst` agent and repeat from step 1 only when:
   - a user answer to an escalated design, requirement or dependency question differs from
     the recommended default (an answer to such a question without a default always counts as
     differing; an answer equal to the default never does). Exception: the user agreeing to add
     a missing native blocker link never loops — step 8's check before approval confirms the
     link;
   - the round changed the scope (an adjacent finding noted under "Out of scope" is not a
     scope change);
   - the updater reports a deviation that changes a decision;
   - an unmeasured runtime question from step 3 is open, unless the analyst already reported it
     as not measurable.

   An answer to an adjacent-finding question (drop, the default; note under "Out of scope";
   separate issue) never starts another round. Every later round is step 1's scoped follow-up
   round; if the round changed no section, the
   next launch prompt says so and the round only measures. Do NOT stop or wait for user input
   between rounds — the loop is automatic.
```

### 6. Step 8

New bullet before "Launch the **issue-approver agent**":

```markdown
   - **Check before approval** — before every `issue-approver` launch, view the issue once
     (`github_issue_view`) and check: every decision of the last updater brief is present,
     `## Decisions` and `## Dependencies / references` survive if the issue had them when this
     run started (Setup step 2) or a brief of this run added them (a section the issue never
     had is not missing), and every native blocker the
     user agreed to add shows on the `Blocked by:` line. A missing blocker link → ask the user to
     add it; no `issue-approver` launch before it is there. Other missing items → one more
     `issue-updater` launch (no new analyst round), then view again; still missing → stop and
     report. Step 5's updater-failure rule applies to that launch.
```

Under the existing "After approval to `status-02`" bullet, add sub-bullets right after the
sentence about the re-analysis session. Do not create a separate paragraph elsewhere:

```markdown
     - **Re-analysis at `status-01b`** — an issue that starts this run at
       `status-01b:analysed-awaiting-blocker` is a re-analysis (started by vscodeclaude for
       issues assigned to the user, or by `/epic_run`'s final round). Before round 1, read the
       `Blocked by:` line from Setup step 2 as `issue_approve` step 3 does: an open blocker →
       stop and report "still blocked by #N", no status change; unreadable blockers or a failed
       lookup → stop and report. All blockers closed → run the workflow under step 6's one-pass
       rule; step 6's loop triggers and step 7 still apply.
     - Round 1's analyst brief adds:
       - each blocker from the `Blocked by:` line, with its PRs from the `PR:` lines of that
         blocker's `github_issue_view`. No `Blocked by:` line → say there are no blockers to
         name. A closed blocker without a `PR:` line → "no PR found via the issue view", and the
         run proceeds. A cross-repo blocker that isn't a reference project → only its ref;
       - "The merged implementations may differ from what the issue assumes — check every
         interface the issue relies on (names, signatures, orders / registries, files near the
         size limit).";
       - confirm each blocker's code is on `origin/<base>` — a restarted session may only have
         fetched, so the local base can lag.
     - Approval follows `issue_approve`'s rules: `01b` → `02`, or the issue stays at `01b` with
       a new open blocker.
```

### 7. Analysis Log Format

- `**Triage**` placeholder: `{per finding: in scope / adjacent; autonomous / escalate, with brief reason; defaults taken}`
- New line right after `**Issue updated**: …`:
  `**Updater deviations**: {the updater's "Differs from your brief": none, or each deviation; decision-changing ones are findings}`

### 8. Triage table and Escalation paragraph

- Table row: replace `Priority / ordering between alternatives` with
  `Alternatives without a KISS / existing-structure default`. Keep "Breaking changes / API
  surface decisions" and "Follow-up issues or splitting the scope".
- `**Escalation:**` paragraph: "If you are unsure whether something is autonomous or needs user
  input, default to asking — except a design question with a KISS / existing-structure default
  that changes neither scope nor requirements (step 3). The cost of one extra question is low;
  the cost of a wrong assumption about scope is high."

## HOW

- Use `mcp__mcp-workspace__edit_file`, one call per anchor, with the current text as
  `old_string`.
- Do not change the frontmatter or `allowed-tools`. Every needed tool (`github_issue_view`) is
  already allowed.
- Name no `.py` file, no `_is_issue_eligible` and no G6 / `park.py`.

## ALGORITHM

```
read SKILL.md; verify the 9 anchors (else .blocked.txt + stop)
apply edits 0..8 top to bottom
re-read: each rule stated once (autonomous default in step 3, loop triggers in step 6,
         pre-approval check and 01b in step 8); #1558 text intact
check deploy-neutral terms and paths
run checks
```

## DATA

- Log round block: `**Engineer findings**`, `**Triage**` (now with defaults taken),
  `**User decisions**`, `**Accumulated decisions**`, `**Issue updated**`,
  `**Updater deviations**` (new), `**Status**`.

## Tests (TDD)

No new tests. No test pins this wording, and a wording test would freeze prompt text. The guard
is the existing deploy tests, `tests/cli/commands/test_init_deployed_neutral.py` and
`tests/cli/commands/test_init_deployed_paths.py`.

## Checks

- `mcp__mcp-tools-py__run_pytest_check` with
  `extra_args=["-n", "auto", "tests/cli/commands/test_init_deployed_neutral.py", "tests/cli/commands/test_init_deployed_paths.py"]`
- Fast unit suite (marker exclusion list from `.claude/CLAUDE.md`), `run_mypy_check` and
  `run_ruff_check` — all pass.
- `run_format_code` before the commit.
