# Step 3 — Skill flow and docs

See [summary.md](./summary.md) for the overall design.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_3.md`). First check the
> precondition below. Then implement only this step: the skill and the docs, no code change. Run
> pylint, pytest (fast unit tests) and mypy as described in `.claude/CLAUDE.md`; all must pass. Run
> `run_format_code`, then make one commit.

## Precondition

`.claude/skills/jenkins_watch/SKILL.md` has a `your-turn` row (#1513's skill changes merged and
this branch rebased onto them). If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `.claude/skills/jenkins_watch/SKILL.md`
- `.claude/CLAUDE.md` (Jenkins section)
- `docs/repository-setup/claude-permissions/tool-inventory.md`
- `docs/repository-setup/internal.md`
- `docs/processes-prompts/claude_cheat_sheet.md`

## WHAT — `SKILL.md`

Keep #1513's result rows and analysis steps. Change only the following.

- **`allowed-tools`:** add `"Bash(tools/jenkins_watch_follow.sh *)"` (same form as the watcher
  entry) and `TaskStop`. Not `Monitor`.
- **Intro:** replace "…not by you, so waiting costs no tokens" with: the watcher polls; a Monitor
  on `tools/jenkins_watch_follow.sh` reports each new build, status change and `RESULT:` in the
  chat. Each event is a model turn over the whole conversation, so only event lines reach the
  chat (log-scan lines stay in the file).
- **Run folder rule:** the folder also holds `watch_<n>.out` (one per watcher run) and its
  `.cursor` file.
- **Step 1 (start), used for every start and restart:**
  1. Stop the armed Monitor, if any (`TaskStop` with the latest Monitor task id).
  2. Pick n: `search_files(glob="<run folder>/watch_*.out")`. n = highest number + 1 (compare
     numerically: string order puts `watch_10.out` before `watch_2.out`), 1 if none.
  3. Start the watcher in the background as today, plus `--output <run folder>/watch_<n>.out`.
  4. Load `Monitor` via ToolSearch and arm it: command `tools/jenkins_watch_follow.sh <run
     folder>/watch_<n>.out`, `timeout_ms` 1800000. Remember its task id as the latest.
  5. If the watcher exits 2 because the file exists (`--output: … exists`; another session, same
     issue and date): `TaskStop` that Monitor, pick n again, restart. The message is on stderr,
     so the completion notice may show only the exit code: on any exit 2, read the background
     task output with native `Read` (as step 2 does for stderr-only endings, with CLAUDE.md's
     justification) and check for `--output: … exists`. Only then go back to step 1; any other
     exit 2 goes to step 2. Don't delete or touch the
     other session's files (`watch_<n>.out`, its `.cursor`). Our Monitor may already have
     advanced that shared `.cursor`, so tell the user in one line that the other session's
     follower may have skipped lines and that they should check that session.
- **New: notices table** (while the watch runs):

  | Notice | Action |
  |---|---|
  | Monitor event (one or more lines) | One short line to the user, no tool calls. A `  label: a → b` line and a timestamped `label:` line are one step, also across two notifications |
  | Monitor expired (also the 10-min cap under `-p`) | Re-arm: same command, new task id |
  | Follower exit 0 (after `RESULT:`) | Nothing; wait for the completion notice |
  | Follower non-zero exit | Re-arm once. A second non-zero exit in a row → stop re-arming, tell the user in one line |
  | Monitor stopped for too many events | Don't re-arm; tell the user in one line |
  | Watcher completion notice, exit 2 | Read the background task output with native `Read` (stderr; as in step 2). It holds `--output: … exists` → `TaskStop` the Monitor → back to step 1 with a new n (step 1.5). Otherwise → next row |
  | Any other watcher completion notice | `TaskStop` the Monitor if still armed → step 2 |

  Rules under the table:
  - Act on a Monitor end notice only if its task id is the latest armed one; ignore end notices of
    Monitors you stopped.
  - One follower at a time.
  - The completion notice always leads to step 2, whatever the Monitor did — except the
    `--output: … exists` exit 2, which goes back to step 1.
- **Step 2 (read):** read `<run folder>/watch_<n>.out` of the current run with `read_file` and
  act on its `RESULT:` line. No `RESULT:` line means a stderr-only ending (exit 2 other than
  `--output: … exists`, which step 1.5 handles; a traceback;
  exit 3 with "Jenkins not configured" or `Error: …`): take the cause from the completion notice
  or the background task output. That output lies outside the project, so use native `Read` with
  CLAUDE.md's justification.
- **Restart rows / "offer to restart":** "restart the watcher" means step 1 (new n, new Monitor).
- **Clean up:** `TaskStop` the Monitor before `delete_directory` (Windows may hold the file open).

## WHAT — docs

- `.claude/CLAUDE.md` Jenkins bullet: "(runs `tools/jenkins_watch.sh --output …` in the
  background; a Monitor on `tools/jenkins_watch_follow.sh` reports each new build and status
  change in the chat; logs go to `.scratch/jenkins_watch_<issue or all>_<date>/`, deleted when the
  watch ends)".
- `tool-inventory.md`, `tools/jenkins_watch_follow.sh` row: "Follows the watcher's `--output`
  file for the Monitor tool; stdlib only; writes only a `<file>.cursor` next to the file it
  follows". Pre-approved by: "`settings.local.json`, `jenkins_watch` skill". The `jenkins_watch`
  skill also grants `TaskStop`: add it to the sentence about turn-scoped skill grants if that
  sentence lists grants.
- `internal.md` tools table:
  - `tools/jenkins_watch.py` row: add "`--output FILE` copies stdout to a new file for the
    follower".
  - New row after it: `tools/jenkins_watch_follow.py` (+ `.bat` / `.sh`) | "Print the event lines
    (timestamped and `label:` lines) a `jenkins_watch.py --output` file gains, resuming from a
    `.cursor` file; exits after `RESULT:`; run by the Monitor tool in `/jenkins_watch`".
- `claude_cheat_sheet.md` `/jenkins_watch` row: "Follow an issue's (or all) Jenkins builds in the
  background, each new build and status change reported in the chat; analyse when …". Keep #1513's
  list of results.

## HOW / ALGORITHM / DATA

Docs only; no code, no data structures. Keep markdown links unchanged.

## Commit

`docs(jenkins_watch): report each step in the chat via the Monitor tool`
