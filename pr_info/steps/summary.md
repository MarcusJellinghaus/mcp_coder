# Summary — #1558 issue_analyse_supervisor: scope guard, supervisor-added facts, scoped follow-up rounds

## Goal

Make `issue_analyse_supervisor` runs cheaper and safer. All changes are to the Markdown prompt
text of one skill, two agents and one helper skill. There are no Python code changes.

1. **Scoped follow-up round:** every analyst round after round 1 checks only the sections that
   changed, plus text that mentions their terms.
2. **Supervisor-added facts:** facts the supervisor adds go into the issue marked "unverified"
   until an analyst has checked them.
3. **Scope guard:** each finding is classified in scope / adjacent before triage. An adjacent
   finding becomes one user question, with "drop" as the default.
4. **Core intent:** one log line per run. The scope guard measures findings against it.
5. **Measure before deciding:** a runtime-behaviour question gets a timing measurement before
   anyone decides it.
6. **Robust updater:** the updater fetches the raw body with `body_file`, prefers drafting the
   full body, and re-checks after every write, including a search for invisible characters.
   One corrective write is allowed, then it reports failure, and the supervisor stops.

## Architectural / design changes

Before, the supervisor → analyst → updater loop worked like this:

- Every analyst round re-verified the whole issue.
- The updater wrote back from the rendered (display-only) view.
- Nothing checked findings against the issue's intent.

After:

- **Information flow, round n → round n+1:** the `issue-updater` report lists the changed
  sections by heading → the supervisor passes only that list (section names are not
  conclusions, so Workflow step 1's "no own conclusions" rule holds) → `issue-analyst` limits its
  claim check to those sections and to text mentioning their terms.
- **Supervisor triage, Workflow step 3:** it gains a classification stage in front of the
  unchanged autonomous / escalate table. Unmeasured runtime questions go to the next analyst
  round, not to the user.
- **Supervisor content rules, Workflow step 5:**
  - Facts the supervisor adds are marked "unverified". They sit in changed sections, so the next
    scoped round checks them, and the next updater removes the marker or fixes the fact.
  - An updater failure stops the supervisor.
- **Updater:**
  - The base is the raw body (`github_issue_view(body_file=…)`).
  - After every write: fetch again, read, and run a regex `search_files` for invisible
    characters.
  - One corrective write, then a failure report with the body file path.
- **Log format:** a `**Core intent**:` line under `# Run {n}`, and an in scope / adjacent tag
  on the `**Triage**` line. Slots for #1642 and #1190 lines are left to those issues.
- **Analyst skill (`issue_analyse`) "Focus on":** a measure-before-deciding rule (a scratch test
  that times all variants inside one serial run).

Design choices:

- **KISS:** the existing Workflow step numbers stay, because #1642 refers to steps 2, 3 and 6
  by number. Every new rule goes inside an existing step.
- `issue_update/SKILL.md` stays untouched. `issue-updater.md` overrides its step 2.
- The phrase "final round" is not used. It is reserved for the `01b` re-analysis, which #1642
  adds.
- #1642-owned text stays untouched: the triage table, the Escalation paragraph, step 6's
  one-pass rule, and the report tags.

## Files modified

| File | Change |
|---|---|
| `.claude/skills/issue_analyse_supervisor/SKILL.md` | Core-intent log bullet; scoped follow-up round (step 1); classification + unmeasured runtime questions (step 3); supervisor-added facts + updater failure (step 5); loop on unmeasured question (step 6); log template |
| `.claude/agents/issue-updater.md` | `search_files` tool; base via `body_file`; full-body drafting; re-check after every write; failure handling; report lists changed sections |
| `.claude/agents/issue-analyst.md` | Scoped claim check when the launch prompt names sections |
| `.claude/skills/issue_analyse/SKILL.md` | "Focus on": measure before deciding |

No files are created; no Python modules change. Folders touched: `.claude/skills/`, `.claude/agents/`.

## Tests

No new tests: the issue states that no test pins supervisor / updater wording. These existing
tests guard the change:

- `tests/icoder/test_repo_agents.py`: the updater's tools minus the allow-list must equal
  `{github_issue_edit}`. `search_files` is already allow-listed in
  `.claude/settings.local.json`.
- `tests/cli/commands/test_init_deployed_neutral.py`: no "pytest", "python", `.py` or other
  Python tool names in deployed prose. Say "scratch test".
- `tests/cli/commands/test_init_deployed_paths.py`: no unqualified backticked `docs/…` or
  `tools/…` paths.

## Steps

- [Step 1](./step_1.md): all prompt-text edits in one commit.

Why only one step: every decision spans several files. The scoped round touches the updater
report, the supervisor and the analyst; updater failure touches the updater and the
supervisor; measuring touches `issue_analyse` and the supervisor. Splitting by file leaves
cross-references dangling between commits. Splitting by decision edits the supervisor file five
times.
