# VSCodeClaude

VSCodeClaude opens one VS Code session per GitHub issue that needs human review. The [hub](#the-hub) runs these sessions.

## The hub

```bash
mcp-coder hub
```

**Launch interactive is off by default and has to be switched on**, with the toolbar switch. Each repo also has its own **Launch interactive** toggle in Settings → Repos… (on by default).

While it is on, for the enabled repos the hub:

1. Finds issues requiring human action that are assigned to you (see [Issue Selection](#issue-selection))
2. Clones/updates the repositories into workspace folders
3. Launches VS Code with automated Claude Code sessions

See [Interactive sessions](#interactive-sessions) for what it does with existing sessions.

## Prerequisites

### 1. Trust the Workspace Folder (One-time Setup)

Before using vscodeclaude, you need to trust the workspace base folder in VS Code. This prevents trust prompts for each new session:

1. Open VS Code
2. Go to **File → Open Folder**
3. Select your workspace base folder as defined in the config file  `~/.mcp_coder/config.toml`.
4. Click **"Yes, I trust the authors"** when prompted
5. Close VS Code

After this one-time setup, all session folders created under this directory will be automatically trusted.

### 2. Configuration

Ensure your `~/.mcp_coder/config.toml` has the vscodeclaude section:

```toml
[vscodeclaude]
workspace_base = "C:\\Users\\YourName\\Documents\\your_prefered_folder"  # Windows
# workspace_base = "/home/yourname/your_prefered_folder"        # Linux
max_sessions = 3
# extra_mcp_config = "~/.claude.json"
```

### Extra MCP servers (optional)

Sessions run Claude with `--strict-mcp-config`, so user-scope MCP servers (e.g. a wiki server in `~/.claude.json`) are hidden. `extra_mcp_config` names one more MCP config file that the interactive `claude` launches receive, after the repo's `.mcp.json`.

- Recommended value: `~/.claude.json` — it reuses your user-scope servers.
- Not used for headless steps or sessions whose issue body is untrusted: the wiki's write tools are pre-approved, so untrusted input must not reach them.
- The automated first step of a multi-step session has no extra servers; only the interactive `claude` that follows gets them.
- Checked at session start. A relative path, an unreadable or malformed file, or a server name also defined in the repo's MCP file → error, Claude is not started. A file with no servers → warning, the session continues.

### 3. Repository Setup

Each repository needs a `.mcp.json` (Windows) or the platform MCP file (`.mcp.macos.json`, `.mcp.linux.json`) for Claude Code integration ([which file](repository-setup/claude-code.md#platform-specific-configuration)). See [repository-setup/README.md](repository-setup/README.md) for details.

## Interactive sessions

- **When it acts**: cleanup → restart → launch, whenever sessions or launchable issues change, plus a periodic full pass.
- **Selection**: see [Issue Selection](#issue-selection). At most `max_sessions` sessions (`[vscodeclaude]`, default 3) are launched.
- **Folders**: one per issue under `workspace_base` (see [Session Lifecycle](#session-lifecycle)).
- **Cleanup**: automatic where open windows can be checked (see [Detecting open windows](#detecting-open-windows)). A session that is no longer needed is deleted with its folder once it has been closed for 5 minutes; a folder with local work is kept (see [Session States](#session-states)).
- **Rate limits**: GitHub work pauses until the limit resets (see [GitHub rate limits and caches](#github-rate-limits-and-caches)).
- Sessions of repos no longer in `config.toml` are not handled: delete the folder by hand.

Row actions (right-click):

- **Open session**: starts the issue's session (asks first when all slots are taken), or reopens a closed one after a confirmation. On an open issue that gets no session automatically it starts an intervention session (automation disabled), after a confirmation. It is not offered on a `bot_busy` row without a session: change the status label first.
- **Show session**: brings the open window to front. Double-clicking the **Session** column shows or reopens.
- **Force-delete session folder**: deletes a closed session's folder, also one with local work (the confirmation names what is lost). On macOS it is also offered while the session counts as open only because VS Code listed its window earlier: VS Code is asked again, and the delete is refused if the window is still listed.

Why a session is treated as it is: hover **Next Action** for the detection signals and decision per session. The history is in `~/.mcp_coder/coordinator_cache/vscodeclaude_audit.json`.

`mcp-coder hub --no-launch` makes the hub view-only for that run: no launch, no cleanup, no Open session / Force-delete actions. The saved settings are unchanged.

Each launch, restart or cleanup action writes one `mcp_coder.hub.launch` line to `hub.log` and `hub-launch.log` (`<repo>[#<n>] <kind>[: reason]`). Repeated skips are logged only when they change. For debug logging: `mcp-coder --log-level debug hub`.

## How It Works

### Issue Selection

The hub looks for issues with these status labels (in priority order):

1. `status-07:code-review` - Code review needed
2. `status-04:plan-review` - Plan review needed  
3. `status-01:created` - New issue needs analysis

Issues must also:

- Be assigned to the GitHub user that your token authenticates as (`[github] token` or `GITHUB_TOKEN`). Nothing else is configured: assign the issue to yourself, or no session opens.
- Not already have an active session

An issue whose body is untrusted opens a review-only session: a fixed prompt, and no title or branch in the banner and status file. See [Issue body trust](repository-setup/github.md#issue-body-trust).

### PR-health checks for `status-10:pr-created`

`status-10:pr-created` issues never get a session. `mcp-coder coordinator` on Jenkins checks each one's PR (live GitHub data, no local checkout needed), per repo, only while that repo's executor job has [capacity](repository-setup/jenkins.md#executor-capacity-gate). A busy job → no GitHub call for that repo; detection resumes on the next run with capacity. Launch interactive does not run these checks.

Selected: open issues with `status-10:pr-created`, any assignee, no `ignore_labels` label and no open native blocker. The checks run in a fixed order and at most one acts per run — the rest are re-checked next run:

1. **Merge conflict** → `status-71:merge-conflict` (Jenkins runs `fix-conflict` in the same run)
2. **Failing CI** → `status-81:failing-ci` (Jenkins runs `fix-ci` in the same run)
3. **Open code-scanning alerts** → `status-91:pr-review-comments`. Alerts count only once every CI run on the PR head has completed, and only on a PR whose author is trusted; alerts have no author of their own. A skipped alert query (403/404, e.g. no code scanning on the repo) escalates nothing and prints nothing.
4. **New review feedback** (unresolved thread, or a changes-requested review / "Comment" review / PR comment newer than the last triage; comments and reviews whose first line contains ❌ are ignored) → `status-91:pr-review-comments`. A "Comment" review is a review submitted as *Comment* with a non-empty body; a later approval by the same reviewer does not cancel it, and one by a `[bot]` login (e.g. Copilot's reviewer) or an untrusted author is ignored without the untrusted-feedback line. Only items from trusted authors (`OWNER`, `MEMBER`, `COLLABORATOR`, or `[github] trusted_commenters`) on a PR whose author is trusted count. Untrusted feedback never escalates: the coordinator prints one line per issue (`untrusted PR feedback from @a — review manually`) and writes nothing to GitHub.

On a PR whose author is untrusted, neither review feedback nor alerts are read. The coordinator prints one line per PR (`untrusted PR author @x — review comments and alerts not checked`) and writes nothing to GitHub.

An account that posts PRs or ❌ notes on the owner's behalf (e.g. a Jenkins machine user via `github_credentials_id`) must be `COLLABORATOR` or listed in `[github] trusted_commenters` on both hosts:

- the Jenkins coordinator agent (PR-health) — otherwise its PRs never reach `status-91`;
- the vscodeclaude host (❌ notes in the status file, `workflows/vscodeclaude/status_file.py`) — otherwise its ❌ notes are dropped from the status file.

An open issue with more than one `status-*` label is logged as ERROR on every coordinator run (→ UNSTABLE build) until fixed.

This covers *authors* of PRs and notes. For *issue body editors* only the token user or `trusted_commenters` counts; see [Issue body trust](repository-setup/github.md#accepting-an-external-issue).

`status-91` and the escalation labels `status-73`, `74`, `83` and `84` open an interactive session: `/pr_comment_triage` for `91`, `/rebase` then `/check_branch_status` for `74`, `/check_branch_status` for the others. With [`auto_merge`](configuration/config.md#auto-merge), `status-99f:merge-failed` also opens `/check_branch_status`; `status-99:merged` is display-only. See [PR-health](processes-prompts/processes/71-pr-follow-up.md) for the full label flow.

### Blocked status-02 issues are parked at status-01b

`mcp-coder coordinator` moves an open `status-02:awaiting-planning` issue with an open native blocker to `status-01b:analysed-awaiting-blocker`, instead of skipping it on every run. The rule covers any label that is the `promotes_to` of an entry with `promotes_to_when_blocked` in `labels.json`; `status-02` is today's only one. Each park prints one line, e.g. `coordinator: mcp_coder #518 has 2 open blockers → status-01b`.

- An `ignore_labels` label wins: the issue is skipped and nothing is written.
- Only repos whose executor job has [capacity](repository-setup/jenkins.md#executor-capacity-gate) are checked, as for PR-health.
- `status-01b` missing in the repo → one WARNING, nothing parked. Run `gh-tool define-labels`.

### Dispatch lock

Every `mcp-coder coordinator` cycle, and in the hub only the Launch bot cycle and "Hand to bot", holds `~/.mcp_coder/coordinator_dispatch.lock`, so two cycles never dispatch at the same time. A `coordinator` cycle that gets the lock logs its path at INFO.

A `coordinator` cycle started while the lock is held prints only one line and exits 0:

```
dispatch lock held by <owner> (pid N, since T), cycle skipped (lock file: <path>)
```

`<owner>` is `coordinator` or `hub`; the line reads `held by unknown` when the holder could not be read. The lock is an OS file lock: it is released when the holder exits or dies. A live holder is never taken over. See [Dispatch lock](repository-setup/jenkins.md#dispatch-lock) for the scheduled Jenkins job.

### Session Lifecycle

1. **Workspace Setup**: Creates folder like `mcp-coder_123` in workspace base
2. **Git Clone/Pull**: Clones repository or pulls latest changes
3. **Project Setup**: At launch the session runs `mcp-coder setup --project-dir <folder> --refresh` with the hub's `mcp-coder`, i.e. the steps in the repo's `[tool.mcp-coder.setup]` (Python repos without the table: `uv sync` with the project's extras). The session env is built afterwards: `MCP_CODER_VENV_DIR` names the hub's tool env; `VIRTUAL_ENV` is set only when `<folder>/.venv` has an interpreter
4. **VS Code Launch**: Opens workspace with auto-run task
5. **Claude Session**: Starts appropriate Claude Code command based on issue status

### Session States

The hub's **Session** column shows `▶ open`, `closed`, `dirty`, `folder gone`, `N sessions`, `deleting`, `remove by hand` or `?`; its tooltip has the folder, Git and VS Code state and a `Decision:` line. **Next Action** says what to do or what happens next. The tables below name each decision with a short indicator:

| State | VSCode | Folder | Description | Indicator |
|-------|--------|--------|-------------|-----------|
| Active | Running | Exists | Working normally | `(active)` |
| Closed | Closed | Exists, Clean | VSCode closed, can restart | `-> Restart` |
| Stale | Closed | Exists, Clean | Issue status changed | `-> Delete` |
| Blocked (dependency) | Closed | Exists | Open native "blocked by" issue; restarts once the blocker closes | Blocked (dependency) |
| Dirty | Closed | Has local work | Uncommitted changes, unpushed commits or a stash | `!! dirty` - commit/push or discard |
| Orphaned | Closed | Missing | Folder deleted externally | `-> Remove` |

**Automatic behavior** (while Launch interactive is on for the repo):
- **Closed sessions** are automatically restarted, where open windows can be checked
- **Orphaned sessions** are automatically removed, including the leftover `.code-workspace` file, on every system
- **Stale sessions** with a clean folder are automatically deleted, where open windows can be checked
- **Natively blocked sessions** (open "blocked by" issue) are neither restarted nor deleted; a label-blocked, stale, closed or unassigned session is still deleted
- **Dirty sessions** require manual intervention. A folder is Dirty when it has uncommitted changes, unpushed commits (ahead of upstream, or a never-pushed branch with commits on no remote branch) or a stash; a gone upstream (e.g. the branch was deleted after a squash-merge) counts as pushed, and ignored files are not checked. A dirty folder is never deleted or restarted automatically. Only the checked-out branch is checked
- **Restart and delete wait 5 minutes**: a closed or stale session is restarted or deleted once it has been inactive for 5 minutes (`inactive_since`), however often the cycle runs. Reopening a closed session with Open session does not wait
- **Window closed, folder still referenced (Windows)**: VSCode's shared main process keeps the command line it was started with, so a session whose window is closed can still be referenced by it. Such a session shows `Closed (no_window)`. It is never deleted, only restarted if eligible. To clear it, close all VSCode windows
- **Zombie sessions**: a live session whose folder is missing shows `Running (zombie: <rule>)` on the VS Code line, and Next Action asks you to close the stray window. With `title` it means the window is still open

#### Detecting open windows

| System | How an open session is recognised | Automatic delete and restart |
|--------|-----------------------------------|------------------------------|
| Windows with a working pywin32 | Window title, process command line, stored PID | Yes |
| macOS | Process command line, stored PID, setup process, VS Code's open files, `code --status` | Yes, except while the check can't tell |
| Linux; Windows with a broken pywin32 | Process command line, stored PID; on Linux also the setup process | No |

**Setup process (macOS, Linux).** While the session's `session_setup` process runs (during setup, the automated steps and until Claude exits), the session shows as open and can't be force-deleted. A session without commands starts no Claude, so the process ends right after setup.

**macOS.** Two checks:

1. Every poll looks at the files VS Code holds open. It can rule a window out, but a file stays open after its window is closed, until VS Code quits.
2. If it can't rule the window out, the hub asks `code --status`: only right before Launch interactive would delete or restart the session, and before a Force-delete. VS Code's icon appears in the Dock for a moment.

The answer is remembered until the hub exits:

- **Window listed**: the session counts as open. The hub asks again after 30 minutes at the earliest, so cleanup or restart can come more than 30 minutes after you close the window (quitting VS Code ends the wait).
- **Can't tell**: no automatic delete or restart; asked again after 30 minutes at the earliest.
- **A delete or restart failed**: not retried for 30 minutes.

Between Claude exiting and the first question, a session with an open window shows as closed and doesn't count toward `max_sessions`. A folder queued in `.to_be_deleted` is retried only once the first check rules the window out.

**Where windows can't be checked** (Linux, broken pywin32, macOS "can't tell"). The decision is Skip, `can't check for an open window`, and the hub's texts read as with Launch interactive off:

- Closed session folders stay. Remove them with **Force-delete session folder**. If that fails, the folder is not queued for retry: close what holds it and Force-delete again.
- Closed sessions aren't restarted. Reopen them with **Open session**. It refuses a session whose folder is missing, or whose issue is closed, unassigned, natively blocked, has an ignore label (e.g. `Epic`), has no status label or a status that needs no session, or has unknown facts. For those, Force-delete is the only route.
- No new session starts for an issue while its old folder exists, also after a status change; **Open session** on the old one continues it.
- A window left open after Claude exits frees its slot, so open windows can exceed `max_sessions`.
- On Linux and with a broken pywin32, folders already queued in `.to_be_deleted` are never retried: delete them by hand. The Session column shows `remove by hand`.

**Not detected:** VS Code Insiders, VSCodium, VS Code with a separate `--user-data-dir` (on macOS only the setup process protects such a session), and a `claude` started by hand after the setup process ended.

### Session decision rules

#### Branch rules

Sessions open for labels with category `human_action` in `labels.json` (`StatusInfo.category` from `load_label_catalogue()`, `config/label_config.py`); see [Issue Selection](#issue-selection).

Branch handling:
- status-01:created: Use linked branch if exists, fall back to 'main' if not
- status-04:plan-review: REQUIRE linked branch, skip if missing
- status-07:code-review: REQUIRE linked branch, skip if missing

Restart behavior:
- Every restart runs 'git fetch origin' to sync with remote
- status-01 restarts: Stay on current branch, fetch only
- status-04/07 restarts: Verify linked branch, checkout if different, pull
- Status changes (01→04): in the normal cycle a changed status makes the session stale. A clean folder is deleted, a dirty one is kept. "Open session" does switch to the linked branch

Intervention sessions:
- Follow same branch rules as normal sessions
- is_intervention flag doesn't affect branch requirements

#### Restart verification

Restart runs only for sessions the assessment decided to restart. Unknown issue facts mean skip. A failed step before the launch means no launch.

1. git fetch origin (always, all statuses); if it fails → skip: `Git error`
2. If status-04/07:
   a. Get linked branch from GitHub API
   b. If no linked branch or the lookup failed → skip: `No branch`; if the lookup is ambiguous → skip: `Multi-branch`
   c. Check the folder is clean. The assessment already skips dirty folders (`!! dirty`, see [Session States](#session-states)), so this fails only when the folder became dirty after the assessment → skip: `Dirty`
   d. git checkout <linked_branch>
   e. git pull
   f. If checkout or pull fails → skip: `Git error`
3. Update .vscodeclaude_status.txt with branch name
4. Regenerate session files
5. Launch VSCode

##### Restart skip reasons

A skipped restart names one reason. It appears in the log, in the Next Action tooltip (`skipped: <reason>`) and in the "Open session" message. The branch reasons carry the `branch check:` prefix there, e.g. `branch check: No branch`.

- `No branch`: the status needs a linked branch (`requires_branch` in `labels.json`), and no linked branch was found or the lookup failed
- `Multi-branch`: the lookup is ambiguous. Three causes: several linked branches, several open PRs, or several branch names matching the issue number. Removing a link helps only for the first
- `Git error`: fetch, checkout or pull failed
- `Dirty` (shown as `branch check: Dirty`): rare; the folder became dirty after the assessment, which skips dirty folders before restart
- `issue data missing`
- `repo … not in config`
- `workspace file missing`
- `launch failed: …`
- `status update failed: …`, `branch check failed: …`, `session files not updated: …`
- `window opened, session not saved` (a failure: the window is open, but the session was not stored)

Log levels: `repo … not in config` is INFO; launch errors and `window opened, session not saved` are ERROR; the others are WARNING.

#### Status indicators

The names the tables below use for each decision:

- (active): VSCode is running
- !! dirty: Folder has local work (see [Session States](#session-states)); never restarted or deleted automatically
- !! issue facts unknown: The issue state could not be read; the session is neither restarted nor deleted
- !! no status label: The issue has no `status-*` label
- -> Needs branch: Eligible issue at status-04/07 needs linked branch
- Blocked (dependency): Open native blocker; kept, not restarted
- -> Delete: Session is stale or label-blocked (ignore label)
- -> Restart: Normal restart needed
- -> Create and start: New session can be created

#### Decision matrix

##### Launch behavior (new sessions)

| Status | Branch State | Action | Reason |
|--------|--------------|--------|--------|
| 01:created | No linked | Launch on `main` | Fallback allowed for status-01 |
| 01:created | Has linked | Launch on linked | Use linked branch if available |
| 04:plan-review | No linked | Skip, log error | Branch required for status-04 |
| 04:plan-review | Has linked | Launch on linked | Normal flow |
| 04:plan-review | Multiple linked | Skip, log error | Ambiguous branch state |
| 07:code-review | No linked | Skip, log error | Branch required for status-07 |
| 07:code-review | Has linked | Launch on linked | Normal flow |
| 07:code-review | Multiple linked | Skip, log error | Ambiguous branch state |
| 10:pr-created | Any | No session | PR-created issues don't need sessions |

##### Restart behavior (existing sessions)

| Status | Branch | VSCode | Folder | Blocked | Git Fetch | Action | Indicator |
|--------|--------|--------|--------|---------|-----------|--------|-----------|
| 01 | Any | Running | Any | No | - | No action | (active) |
| 01 | Any | Closed | Clean | No | Success | Restart, stay on branch | -> Restart |
| 01 | Any | Closed | Dirty | No | - | Skip (assessment) | !! dirty |
| 01 | Any | Closed | Clean | Yes | - | Delete | -> Delete |
| 01 | Any | Closed | Clean | No | Failed | Skip | Skip: Git error |
| 04 | No linked | Closed | Clean | No | Success | Skip | Skip: No branch |
| 04 | Multiple | Closed | Clean | No | Success | Skip | Skip: Multi-branch |
| 04 | Has linked | Running | Any | No | - | No action | (active) |
| 04 | Has linked | Closed | Dirty | No | - | Skip (assessment) | !! dirty |
| 04 | Has linked | Closed | Clean | No | Failed | Skip | Skip: Git error |
| 04 | Has linked | Closed | Clean | No | Success | Checkout + pull + restart | -> Restart |
| 04 | Has linked | Closed | Clean | Yes | - | Delete | -> Delete |
| 07 | No linked | Closed | Clean | No | Success | Skip | Skip: No branch |
| 07 | Multiple | Closed | Clean | No | Success | Skip | Skip: Multi-branch |
| 07 | Has linked | Running | Any | No | - | No action | (active) |
| 07 | Has linked | Closed | Dirty | No | - | Skip (assessment) | !! dirty |
| 07 | Has linked | Closed | Clean | No | Failed | Skip | Skip: Git error |
| 07 | Has linked | Closed | Clean | No | Success | Checkout + pull + restart | -> Restart |
| 07 | Has linked | Closed | Clean | Yes | - | Delete | -> Delete |
| Any | Any | Closed | Clean | Native | - | Hold | Blocked (dependency) |

Blocked = Yes means an ignore label; Native means an open native "blocked by"
issue and no other reason to delete the session. `Skip: <reason>` is a
[restart skip reason](#restart-skip-reasons), not a status indicator.

Delete and Restart in this table assume open windows can be checked; otherwise
both are Skip, `can't check for an open window`
([Detecting open windows](#detecting-open-windows)).

##### Status display (no existing session)

| Status | Branch State | Issue State | Indicator |
|--------|--------------|-------------|-----------|
| 01 | Any | Open, eligible | -> Create and start |
| 04 | No linked | Open, eligible | -> Needs branch |
| 04 | Multiple linked | Open, eligible | -> Needs branch |
| 04 | Has linked | Open, eligible | -> Create and start |
| 07 | No linked | Open, eligible | -> Needs branch |
| 07 | Multiple linked | Open, eligible | -> Needs branch |
| 07 | Has linked | Open, eligible | -> Create and start |
| 10:pr-created | Any | Open | (No session row) |

#### Priority order

Priority order for restart decisions. The assessment decides the first three
before restart runs; the branch reasons come from restart, after a Restart
decision:

```
active
ignore label / stale -> Delete (clean) / Skip (dirty)
native blocker -> Hold
Restart -> restart skip reasons
```

1. VSCode running → (active)
2. Ignore label or stale (status changed to ineligible) → -> Delete for a
   clean folder; a dirty folder is skipped (`!! dirty`)
3. Open native blocker → Blocked (dependency); replaces only a Restart that
   already passed the guard. A stale, closed or unassigned session is still
   deleted, and the time guard's skip ("inactive less than 5 min, waiting
   before acting") still beats it.
4. Restart → -> Restart; restart itself may then skip with a
   [restart skip reason](#restart-skip-reasons) (No branch, Multi-branch,
   Git error, …)

Where [windows can't be checked](#detecting-open-windows), Delete and Restart
become Skip before the time guard is looked at; only a Hold still wins once the
guard has passed.

#### Scenarios

##### Scenario 1: Fresh Planning Session

```
Status: 04:plan-review
Branch: feature/issue-123 (linked)
VSCode: Not running
Folder: Does not exist
Action: Create folder, clone, checkout feature/issue-123, launch VSCode
```

##### Scenario 2: Planning Approved, Status Changed

```
Initial: Status 04:plan-review on feature/issue-123
User approves plan, status changes to 05:bot-pickup
VSCode: Running
Action: No restart (bot status ineligible), marked stale for cleanup
Display: "(active)" while VSCode runs; once the window is closed and the
         5-minute wait is over: "-> Delete"
```

##### Scenario 3: Restart After VSCode Closed

```
Status: 07:code-review
Branch: feature/issue-123 (linked)
VSCode: Closed (user closed it)
Folder: Clean (no uncommitted changes)
Restart flow:
  1. git fetch origin
  2. Get linked branch: feature/issue-123
  3. Check dirty: Clean
  4. git checkout feature/issue-123
  5. git pull
  6. Regenerate session files
  7. Launch VSCode
```

##### Scenario 4: Restart Blocked by Uncommitted Work

```
Status: 04:plan-review
Branch: feature/issue-123 (linked)
VSCode: Closed
Folder: Dirty (user made changes)
Action: Skipped by the assessment, restart does not run
Display: "!! dirty"
Reason: A dirty folder is never restarted automatically
```

##### Scenario 5: Issue Moved to Code Review, No Branch

```
Status: 07:code-review
Branch: None linked (forgot to link in GitHub)
VSCode: Closed
Action: Skip restart
Reason: No branch (in the log, tooltip, Open session message); status-07 requires a linked branch
```

##### Scenario 6: Ambiguous Branch

```
Status: 04:plan-review
Branch: Ambiguous lookup: several linked branches, several open PRs, or
        several branch names matching the issue number
VSCode: Closed
Action: Skip restart
Reason: Multi-branch (in the log, tooltip, Open session message)
Fix: Unlinking all but one branch in GitHub helps only when several
     branches are linked
```

##### Scenario 7: Status-01 Without Branch

```
Status: 01:created
Branch: No linked branch
VSCode: Not running
Folder: Does not exist
Action: Create folder, clone, checkout main, launch VSCode
Display: "-> Create and start"
Reason: Status-01 allows fallback to main
```

##### Scenario 8: Network Failure on Restart

```
Status: 04:plan-review
Branch: feature/issue-123 (linked)
VSCode: Closed
Folder: Clean
git fetch origin: FAILS (network down)
Action: Skip restart
Reason: Git error (in the log, tooltip, Open session message); can't proceed without fetch
```

#### State transitions

```
NEW ISSUE (status-01:created)
    ├─► Has linked branch → Launch on linked branch
    └─► No linked branch → Launch on main

PLANNING PHASE (status-04:plan-review)
    ├─► Has linked branch + clean → Launch/restart
    ├─► Has linked branch + dirty → Skip (!! dirty)
    ├─► No linked branch → Skip (reason: No branch)
    └─► Ambiguous branch lookup → Skip (reason: Multi-branch)

CODE REVIEW (status-07:code-review)
    ├─► Has linked branch + clean → Launch/restart
    ├─► Has linked branch + dirty → Skip (!! dirty)
    ├─► No linked branch → Skip (reason: No branch)
    └─► Ambiguous branch lookup → Skip (reason: Multi-branch)

PR CREATED (status-10:pr-created)
    └─► No session created (displayed separately)
```

### Generated Files

Each session creates:

| File | Purpose |
|------|---------|
| `<repo>_<issue>.code-workspace` | VS Code workspace file |
| `.vscodeclaude_start.bat/.sh` | Thin launcher — bootstraps into `python -m mcp_coder.workflows.vscodeclaude.session_setup` (gitignored) |
| `.vscodeclaude_session.json` | Typed session spec consumed by `session_setup` at launch (gitignored) |
| `.vscode/tasks.json` | Auto-run task on folder open |
| `.vscodeclaude_status.txt` | Session status (gitignored) |

For an untrusted issue body, the banner and `.vscodeclaude_status.txt` use an untrusted variant (warning line, no title, no `Branch:` line), and `title` in `.vscodeclaude_session.json` is blank.

### Session Storage

Sessions are tracked in:
- **Windows**: `%USERPROFILE%\.mcp_coder\coordinator_cache\vscodeclaude_sessions.json`
- **Linux**: `~/.mcp_coder/coordinator_cache/vscodeclaude_sessions.json`

### GitHub rate limits and caches

`coordinator` and the hub share one GitHub API budget when they use the same token; the Jenkins coordinator may use a different one (e.g. a machine user). On the first rate-limit error they stop all remaining GitHub work and log one line with the reset time (`reset time unknown` for GraphQL and retry errors). `coordinator` then exits 0; the hub pauses until the reset (5 min when unknown).

- **Coordinator partial dispatch** is the exception: if the Jenkins job was started but the label update failed for any reason (rate limit included), an ERROR names the issue and the command exits non-zero. Later runs skip the issue while that build runs.
- **Hub full pass**: when it hits the limit, cleanup and session bookkeeping still run, so orphaned sessions are still removed; restart and new launches wait.
- A session whose issue state is unknown is skipped (neither restarted nor deleted); one whose folder is gone is still removed.
- [Issue body trust](repository-setup/github.md#issue-body-trust) lookups are never cached: one lookup per gated issue per run.

#### `coordinator --all` slowdown

Each `coordinator --all` run saves the GitHub budget it saw (`core`, `graphql`) and any rate-limit pause. The next run skips while they say it is not due, using the hub's budget tiers on the one-minute schedule:

| Lowest remaining budget | Runs |
|-------------------------|------|
| ≥ 50 % | every minute |
| ≥ 20 % | every 2 min |
| ≥ 5 % | every 4 min |
| < 5 % | not before the budget resets |

- After a rate limit, no run starts before `paused_until`: the reset time, or 5 min when the error has none.
- A skipped run logs one line and exits 0, e.g. `GitHub budget low (core 900/5000), coordinator run skipped; next run not before 2026-12-25 10:04:00 UTC` (or `GitHub rate limit pause, …`).
- `--repo NAME` and `--force-refresh` never skip; `--repo` neither reads nor writes the file.
- State file: `~/.mcp_coder/coordinator_budget.json`, per machine and user account. A missing, broken or impossible file (start in the future, reset more than 65 min ahead) means a normal run.

Cache files live next to `.issues.json` (same directory, same repo prefix), per machine and user account (`~/.mcp_coder/coordinator_cache/`):

| File | Contents | Used by |
|------|----------|---------|
| `<repo>.prs.json` | Open PRs and PR-health results | coordinator and hub |
| `<repo>.branches.json` | Issue → branch lookups | coordinator and hub |

Workflows that update the final label (`--update-labels`, and always for `fix-conflict`) retry a failed update once after ~30 s, then exit non-zero.

To log every GitHub request, enable `traffic_log` in the [`[github]` config section](configuration/config.md#github).

## Troubleshooting

### Sessions showing "folder gone"

The session folder was deleted but the session is still tracked. Switch **Launch interactive** on (toolbar and the repo): the hub removes the session.

### Sessions showing "dirty"

The folder is Dirty: uncommitted changes, unpushed commits or a stash (see [Session States](#session-states)). Either:
1. Open the folder, commit and push your changes
2. Or discard them: `git checkout .` for uncommitted changes, `git stash drop` for a stash, `git reset --hard @{u}` for unpushed commits on a branch with an upstream

With Launch interactive on, the hub then restarts the session or, if it is no longer needed, removes it (not [where windows can't be checked](#detecting-open-windows)). To drop the local work instead, right-click → **Force-delete session folder**.

### Closed sessions are not removed or restarted

- Next Action tooltip says `can't check for an open window` → see [Detecting open windows](#detecting-open-windows): use **Force-delete session folder** or **Open session**.
- macOS, window closed recently → the hub may wait more than 30 minutes; **Force-delete session folder** works at once, as does quitting VS Code.

### A session stays "▶ open" after its window is closed

- macOS, Linux: its setup process still runs, e.g. waiting at an error prompt. End it in its terminal.
- macOS: VS Code listed the window earlier. **Force-delete session folder** asks again.

### "Access is denied" errors on Windows

Git pack files may be read-only. This is handled automatically; a folder that cannot be deleted is queued in `.to_be_deleted` and retried. If issues persist:

- Close any applications that may have the repository open
- Delete the problematic folder manually

### VS Code not launching

Ensure `code` is in your PATH:

```bash
code --version
```

If not, add VS Code to PATH via VS Code: `Ctrl+Shift+P` → "Shell Command: Install 'code' command in PATH"

### Keyboard focus jumps between session windows (Windows)

With several session windows open, another window can occasionally steal focus while you are typing. The generated session files no longer raise windows in the background - only launching or restarting a session does, which is intended.

Windows that were already open keep their old `.vscode/tasks.json` until they are closed and restarted - sessions pick up the new file on the next restart, there is nothing to migrate.

As a cause-agnostic backstop, tell Windows to flash the taskbar instead of switching focus when a background app asks for the foreground:

1. Open `regedit` and go to `HKEY_CURRENT_USER\Control Panel\Desktop`.
2. Set `ForegroundLockTimeout` (DWORD) to a non-zero value - e.g. `30000` (decimal), i.e. 30 seconds.
3. Reboot; the setting is read at logon.

A value of `0` lets any application take the foreground immediately.

### Trust prompts for each folder

Follow the [one-time trust setup](#1-trust-the-workspace-folder-one-time-setup) above.

## See Also

- [CLI Reference](cli-reference.md) - All mcp-coder commands
- [Repository Setup](repository-setup/README.md) - Configuring repositories for automation
- [Configuration](configuration/config.md) - Full configuration reference
