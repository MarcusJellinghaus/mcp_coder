# Step 3: operator body and `/epic_run` skill — issue number, `waiting: <log path>`, no self-written notice

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md`.
> These are Markdown-only edits to `.claude/agents/epic-run-operator.md` and `.claude/skills/epic_run/SKILL.md`.
> No new unit tests: the repo tests don't pin these bodies. Keep the edits short and in the files' existing
> style. Run the project's checks, which include the repo agent and skill tests, then make one commit.

## WHERE

- `.claude/agents/epic-run-operator.md`
- `.claude/skills/epic_run/SKILL.md`

## WHAT

### Agent body (`.claude/agents/epic-run-operator.md`)

1. In the **`merge` operation**, replace:
   > Never start a second one. Wait for its completion notice and take the exit code from it.
   > Then call `read_file` on that log path.

   with this content:
   > `<N>` is the issue number: `merge-pr` finds that issue's PR, so the PR number it reports normally
   > differs from `<N>`. That is not a mismatch.
   >
   > Never start a second one. After the call, end your turn with exactly `waiting: <log path>`: no other
   > tool call, no other text. The completion notice resumes you. Take the exit code only from that notice,
   > and never write a notice yourself. Then call `read_file` on that log path.

   The rest of the reporting text stays: the log path, the `merged PR #` / `refused: ` line, the exit code and
   so on.
2. Change **"Failures"** to:
   > If the operation's own call prompts, is refused or fails, stop and report. Never retry another way.
   > A denied extra call before the completion notice: don't retry it; in a `merge`, still end your turn with
   > `waiting: <log path>`. After the completion notice, always go on to `read_file` the log and send the
   > final report, never another `waiting:` message.

Frontmatter: unchanged.

### Skill (`.claude/skills/epic_run/SKILL.md`)

1. **"Merging" → "How"**: add two sub-bullets after the "Read the result from its report" bullet:
   - After the `merge-pr` call, the operator ends its turn with `waiting: <log path>`.
     - An `epic-run-operator` task notification with that text is interim: one short line, no tool calls, no
       status-table rebuild. Keep waiting for its final report.
     - The task still counts as running: for "never while … still running" and the 3-runs count ("When"),
       and for `TaskStop` ("Withdrawn while running").
     - The rule keys on the source, an operator task notification, not on the `waiting:` prefix alone:
       list-mode watcher lines use it too.
   - `merge <N>` takes the issue number. The reported `merged PR #<pr> for issue #<N>` normally names a
     different PR number, which is not a mismatch.
2. **"Status table" → "Event"**: extend the existing exception bullet:
   > except `EVENT: heartbeat`, a capacity `EVENT: waiting` (`watch_list_mode.md`, "Epic mode") and an
   > `epic-run-operator` task notification `waiting: …` ("Merging", "How") → one short line, no tool calls;

3. **"Operator"**: change the stop rule "A report that the call prompted, was refused or failed → a stop." to:
   > A report that the operation's own call prompted, was refused or failed → a stop.

   A denied extra call that the operator mentions in its report is not a stop.

Leave the rest of the skill unchanged.

## DATA

The operator's interim turn text is exactly `waiting: <log path>`, e.g. `waiting: .scratch/merge_pr_12.log`.

## Done when

- The agent body states the issue-number meaning, the `waiting: <log path>` turn end, exit code only from the
  notice, never write a notice yourself, and the narrowed Failures rule.
- The skill states the interim handling in "Merging" → "How" and in the "Event" list, keyed on the operator
  task notification, with the task still counting as running.
- The repo agent and skill tests pass.
- One commit.
