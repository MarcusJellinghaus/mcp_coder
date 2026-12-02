# Summary — #1518 `epic_run`: one Claude session works through an epic's sub-issues

## Goal

New user-only skill `/epic_run <epic>`. One Claude session (the "manager") works through an
epic's sub-issues in strict sub-issue order:

- it analyses the next sub-issue early;
- it runs the human steps itself, one after another;
- it watches the bot steps with the `/jenkins_watch` watcher in list mode (`--issues`, #1528);
- it handles failures and the follow-up after each merge;
- it stops only where the process needs the user.

Supporting changes:

- the issue-analysis log moves to `.scratch/logs/` and is kept;
- `--repo owner/repo` support in the issue-analysis and issue-update skills;
- docs and agent descriptions name `/epic_run` as a launcher.

The source of truth for behaviour is issue #1518 (`github_issue_view(1518, max_lines=1000)`):
its Proposal sections are the skill's runtime text, and its "Background for the author" and
"Constraints" sections explain why. Step files name the sections each step uses.

## Architectural / design changes

This is almost entirely skill and agent text (Markdown). No Python source changes. The only
Python change is a test.

1. **New orchestration layer above the step skills.** `/epic_run` is a skill that runs in the
   main session. It does not duplicate procedures:
   - it reads each user-only step skill's `SKILL.md` and follows it, naming its deltas, as the
     privileged agents already do;
   - it invokes `check_branch_status` directly;
   - it launches the existing agents (`issue-analyst`, `issue-updater`, `issue-approver`,
     `commit-pusher`) directly or through the skills it follows.

   No new agent, no new tool, no new script.
2. **Watcher reuse.** `/epic_run` uses `/jenkins_watch`'s watcher and Monitor follower
   unchanged, in list mode. The list-mode rules (results, notes, exit codes, `--since`,
   `--watch-only`) live in one supporting file, `.claude/skills/epic_run/watch_list_mode.md`.
   `/jenkins_watch`'s own text stays unchanged.
3. **State is GitHub, not the session.** The status table is rebuilt from GitHub on every
   event, so a restarted `/epic_run <epic>` resumes, also after a context compaction. Local
   state is limited to:
   - the watcher run folder `.scratch/jenkins_watch_epic<epic>_<date>/`;
   - the journal `.scratch/logs/epic_run/<epic>_<date>.md`.
4. **Persistent private logs.** `.scratch/logs/` is a new, kept area. No session deletes it.
   - `issue_analyse_supervisor` writes its log to
     `.scratch/logs/issue_analyse_supervisor/<key>_<date>.md`, where
     `<key>` = `<N>`, or `<owner>_<repo>_<N>` for another repo's issue.
   - Every run starts with a `# Run <n>` header; a same-day re-run appends a new one.
   - The log is no longer deleted at Finalize, and the old `pr_info/` path goes away.
5. **Cross-repo flag in one place.** `--repo owner/repo` resolves to a `reference_name`
   exactly as in `issue_approve`'s "Cross-Repo Issues" section. `issue_analyse_supervisor`,
   `issue_analyse` and `issue_update` point there instead of repeating it.
6. **Permissions.**
   - `/epic_run`'s `allowed-tools`: the watcher scripts, `TaskStop`, `Bash(git rebase *)` and
     `github_issue_set_status` (turn-scoped, as `/jenkins_watch` and `/rebase`).
   - `issue-updater` gains the allow-listed `git` and `get_reference_projects`. Its hook
     matcher stays `github_issue_edit` only.

KISS choices (agreed in the plan review):

- one `# Run <n>` rule for all runs, including the first;
- one `<key>` naming rule;
- no optional `allowed-tools` additions on `issue_analyse_supervisor` / `issue_analyse`;
- the `issue-analyst` body stays unchanged: its preloaded `issue_analyse` carries the
  cross-repo rule;
- branch mechanics go into `/epic_run` as four short bullets;
- the doc edits are one line each.

## Files

Created:

- `.claude/skills/epic_run/watch_list_mode.md` (step 3)
- `.claude/skills/epic_run/SKILL.md` (step 4)

Modified:

| File | Step | Change |
|---|---|---|
| `.claude/skills/issue_analyse_supervisor/SKILL.md` | 1, 2 | log path, `# Run <n>`, log kept; `--repo` |
| `.claude/CLAUDE.md` | 1 | scratchpad line: `.scratch/logs/` kept, old log path removed |
| `.claude/skills/issue_analyse/SKILL.md` | 2 | "Cross-repo" section, `argument-hint` |
| `.claude/skills/issue_update/SKILL.md` | 2 | `--repo`, `argument-hint`, `allowed-tools` (+`git`, `get_reference_projects`), body file name |
| `.claude/agents/issue-updater.md` | 2, 5 | `tools:` (+`git`, `get_reference_projects`), scope by repo and number; `description:` |
| `docs/repository-setup/README.md` | 2, 5 | `issue-updater.md` row (cross-repo needs); `issue-analyst.md` row ("Launched by") |
| `tests/icoder/test_repo_skills.py` | 4 | `epic_run` in `STATUS_SKILLS`; `test_epic_run_is_user_only` |
| `.claude/agents/issue-analyst.md`, `issue-approver.md`, `commit-pusher.md` | 5 | `description:` names `/epic_run` |
| `docs/repository-setup/agent-permissions.md` | 5 | "Launched by" column |
| `docs/repository-setup/claude-code.md` | 5 | skill table, agents list |
| `docs/processes-prompts/claude_cheat_sheet.md` | 5 | one row |
| `docs/processes-prompts/development-process.md` | 5 | one line |
| `docs/repository-setup/claude-permissions/tool-inventory.md` | 5 | skill-grant sentence and rows |
| `docs/repository-setup/internal.md` | 5 | pointer in the watcher row |

Not changed:

- `tools/` (watcher);
- `src/`;
- `.claude/settings.local.json` (protected; optional allow-list entries are the user's, after
  merge);
- `docs/processes-prompts/refactoring-guide.md` (its "step 5" is the supervisor's Workflow
  step 5, which is not renumbered).

## Steps

1. Analysis log moves to `.scratch/logs/` (supervisor and `CLAUDE.md`).
2. `--repo` for `issue_analyse_supervisor`, `issue_analyse`, `issue_update` and
   `issue-updater`.
3. `watch_list_mode.md`.
4. `/epic_run` `SKILL.md` and its tests.
5. Launchers and docs.

## Rules for every step

- Use MCP tools only (see `.claude/CLAUDE.md`). No Bash is needed.
- Deployed skill and agent text (everything under `.claude/skills/` and `.claude/agents/`) must
  pass:
  - `tests/cli/commands/test_init_deployed_neutral.py`: no "python", no `.py`, no
    pytest / pylint / mypy / ruff and similar in the body. Name `tools/jenkins_watch.sh`,
    never the watcher's module files.
  - `tests/cli/commands/test_init_deployed_paths.py`: a backticked `tools/…` or `docs/…` path
    needs "in the mcp-coder repository" on the same line. Add the same qualifier by hand for
    `src/mcp_coder/config/labels.json`.
- Name no `.py` file in `/epic_run`'s text, and repeat no step skill's procedure: point to it.
- Checks before the commit:
  - `run_format_code`;
  - `run_pytest_check` with
    `extra_args=["-n", "auto", "-m", "not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not setup_integration and not textual_integration"]`;
  - `run_pylint_check`;
  - `run_mypy_check`.

  All must pass.
- If a precondition fails (e.g. issue #1518 can't be read, a file to edit doesn't contain the
  text the step names), write one line to `pr_info/.blocked.txt` and stop.
