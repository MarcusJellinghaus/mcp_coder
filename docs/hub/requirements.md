# Hub — requirements

Status: agreed; work tracked in epic [#1561](https://github.com/MarcusJellinghaus/mcp_coder/issues/1561). Source: brainstorm of 2026-12-04, plus the leftover items of [#772](https://github.com/MarcusJellinghaus/mcp_coder/issues/772). Open points link to [open-decisions.md](open-decisions.md) by ID (`D-nn`).

## 1. Purpose

One desktop window (`mcp-coder hub`, PySide6) that shows and drives active work across all configured repos: live status, interactive sessions and bot runs. It replaces `mcp-coder vscodeclaude launch` / `status` (and the `.bat` loop around them) and the scheduled `mcp-coder coordinator --all` job.

Goal: Jenkins never needs to be opened. Its summary lives in the hub; the console link is only for digging into a failure.

## 2. Terms

| Term | Meaning |
|---|---|
| Interactive session | A human works on an issue in an IDE with an assistant (VS Code + Claude Code today; iCoder or others later). Today's vscodeclaude sessions. |
| Bot run | A Jenkins build started for an issue (today's coordinator dispatch). |
| Active issue | Open, and either past status 01, or at status 01 and assigned to me. |
| Sleeping issue | Open, at status 01 and unassigned. Shown only in the group and All view modes (R-05). |
| Bot issue / human issue | Classified by the status label's `category` in `labels.json`: `bot_pickup` and `bot_busy` → bot; `human_action` → human. |
| Unassigned issue | Past status 01 but with no assignee, e.g. driven by the Epic Runner. Shown on request; never gets an interactive session (as vscodeclaude today); bot dispatch is unchanged (the coordinator ignores assignees). |
| Work group | Issues connected by sub-issue links (an epic) or native "blocked by" links, across repos. |
| Epic | Parent issue with sub-issues, labelled `Epic` (see R-90). |

## 3. What goes where

| Where | What |
|---|---|
| Hub | Things done often or needing live state: status, sessions, Jenkins, PR health, refresh, merge, assigning an issue to me, opening the issue / PR / console link. |
| GitHub (browser) | Browsing, reading and editing issues. |
| By hand | `config.toml`. The hub offers at most "Open config" (opens the editor) and "Run verify". |

The hub is not a GitHub client and not a config editor.

## 4. Design principles

- **Clutter-free.** A control appears only when it can be used (Merge is in the context menu only on a mergeable PR). Little to do → a calm screen.
- **No inline buttons.** A row's actions are in its context menu; the Next Action text says what to do now (e.g. `ready to merge`).
- **Transparent.** Every row can explain why it is listed and why it got its next action.
- **Live.** The view refreshes itself; the UI never blocks on network calls.
- **Reuse.** The hub is a front-end enhancement and consolidation of existing functionality. Decision logic comes from the existing coordinator, vscodeclaude, PR-health, Jenkins-watch and merge code, not from rewrites. Existing behaviour stays as it is; e.g. an interactive session starts exactly as today (the hub calls vscodeclaude's launch). Each issue names what it reuses and states only what is new; it changes existing behaviour only with a real reason, stated explicitly (D-94).

## 5. Phases

- **Phase 1** — every requirement below except those listed under Phase 3. The hub runs next to today's CLI commands; both use the same logic. Released as one, once all its steps have landed (each step is its own PR on `main`).
- **Phase 2** — clean-up after a successful rollout: removing `mcp-coder vscodeclaude launch` / `status` and the `.bat` loop, possibly the scheduled `mcp-coder coordinator --all` job, and the `Overview` label.
- **Phase 3** — ideas for further features: IDE / assistant setting (R-107), task-list progress (R-110).

Something goes into Phase 2 or 3 only once it is agreed (D-96).

The steps are the sub-issues of epic [#1561](https://github.com/MarcusJellinghaus/mcp_coder/issues/1561); [implementation-plan.md](implementation-plan.md) maps step IDs to issues.

## 6. Functional requirements

### Issue selection and filters

- **R-01** Lists active issues of all repos whose Show toggle is on (R-60), plus closed issues that still have a session folder, until cleanup removes it (view mode Active, R-05). Open issues without any status label (and without an `ignore_status` label) are listed too: yellow, Status `—`, Next Action `no status label — add status-01`.
- **R-02** Checkboxes **Show bot** and **Show human**. Issues waiting for the coordinator (`bot_pickup`) count as bot.
- **R-03** Checkbox **Show unassigned**: issues past status 01 without an assignee. Shown; no interactive session is started for them; bot dispatch treats them as today. A row with attention red or higher is not hidden by Show unassigned; an unassigned row at a session-eligible human step is yellow (`nobody assigned — no session will start`); an unassigned `status-11q` row is yellow too (`nobody assigned — answer or approve on GitHub`), also while only open blockers hold it.
- **R-04** Filters (R-02, R-03, R-108) hide non-matching rows, also members of a work group; a group disappears when no member passes. Rows are greyed only by the view mode (R-05, D-04).
- **R-05** One toolbar list of view modes, last choice remembered (D-04):
  - **Active**: the active issues (R-01), normal colours.
  - **Active groups**: active issues plus the rest of the epic or blocked-by chain around each, not-started members included; normal colours.
  - **Next tasks in groups**: the same rows; issues startable now (not blocked, not started, next in their epic or chain) stand out, all others greyed.
  - **All**: every open issue of the shown repos, normal colours.

### Main view

- **R-10** Columns: Repo, Issue, Title, Status, Blocked by, PR, Jenkins, Session, Turn, Next Action (D-03). The tree's expand arrows and indentation sit in the Title column. Indentation is 16 px per level, scaled with the zoom; every node with children shows a ▸/▾ triangle sized to the font. Every parent node starts expanded, the Pull requests without issue group included; a node the user collapses stays collapsed across refreshes and restarts until expanded again or View → Reset layout (`hub.json` `collapsed`). This replaces #1818 Decision 12 ("new inner nodes start collapsed … nothing persists"). The Session column shows the issue's session state (`▶ open`, `closed`, `dirty`, `folder gone`, `N sessions`, `deleting`, `?`); Folder, Git and VS Code state are its tooltip, plus why a closed session cannot be reopened, and a `Decision: <action> — <reason>` line with what the Launch interactive cycle will do once the 5-minute wait is over; under a delete it adds the rule that closed sessions are removed after 5 min closed, on the next Launch interactive run. A session whose folder is gone gets no colour. The **Turn** column, between Session and Next Action, visible by default, sortable and filterable, shows one glyph for who acts next: 👤 your turn (assigned to you or to nobody), 👥 someone else's turn, ⏳ waiting for the bot, 🤖 bot working, ⏸ on hold, ✓ nothing to do; its tooltip says the glyph's meaning. Next Action says what to do or what happens next (e.g. `continue in VS Code`, `reopens automatically`, `your turn: <step>`, `on hold: blocked by #N`, `bot: queued`, `waiting for @x`); it never restates the session state. A **Blocked by** column lists the row's open blockers as short refs (`#111, #42 (owner/repo)`), `N open` when only their count is known; it is sortable and filterable. An optional **Assigned to** column, hidden by default, lists the assignees' logins (`me` for the current user); it is sortable and filterable.
- **R-11** Status column shows number and name (`01: created`) after a small square chip in the label colour from `labels.json`; the cell keeps the row's attention tint. The label description is the tooltip.
- **R-12** Tree grouped by work group. Inside a group each issue sits under its sub-issue parent, to any depth; blocked-by links never nest. A parent that is not a row shows as `#N <title>`. Standalone issues sit alongside. Repo is a column, not a grouping, so a cross-repo chain is never split.
- **R-13** Epic rows show progress ("3 of 10 done"), only when the issue has sub-issues (`sub_issues_total > 0`). An epic-flagged issue without sub-issues is shown as an ordinary issue: no group, no progress.
- **R-14** Click a column header to sort. A sort keeps the tree: it sorts each level, and a subtree moves with its parent; a parent (a group included) sorts by the extreme value in the sort direction over its own row and its subtree (descending: the highest). Pinned & starred stays on top, then the Label: X groups (R-111); Pull requests without issue (R-43) stays last. The first click sorts ascending, except Status: descending (furthest along on top; `99` / `99f`, merged rows included, come first). Right-click the header, or use View → Columns, to show or hide columns; a column can be hidden by default. Sort, filters, visible columns, column widths and window geometry are remembered between runs.
- **R-15** Next Action tooltip explains why the row is listed and why it got this action (e.g. "folder still exists, VS Code closed, label changed since launch"), from the same signals as `vscodeclaude status --explain`.
- **R-16** Shows when issues were last fetched, per repo.

### Blocking and priority

- **R-20** An issue is held if it carries a label from `ignore_labels` in `labels.json` or has an open native "blocked by" link; issues at `status-11` / `status-11i` / `status-11a` / `status-11ai` are not held by open native blockers (an ignore label still holds them). Adding or removing a hold reason is a `labels.json` edit plus `gh-tool define-labels`; no code change. `blocked` and `wait` stay as they are.
- **R-21** Held issues get no session and no bot run. A row with an open blocker shows 🛑 before its title and names its blockers in the Blocked by column ("#N (repo)"). A held row (ignore label or open blocker) shows `⏸` in the Turn column (R-10), not in the Issue cell; the Issue tooltip explains each label hold from data: its name, colour and description from `ignore_labels`. The issues this one blocks stay in the Next Action and Order tooltips ("blocks …").
- **R-22** Epic order comes from "blocked by"; no separate order field. Sub-issues without open blockers may run in parallel. "Next in epic" = unblocked and not started; highlighted in view mode Next tasks in groups (R-05).
- **R-23** Priority for what needs me: waiting on me (human status, open issue only) → failure statuses → blocking others → next in epic. This priority orders the groups; inside a group the default order is startable first (work-order position), and priority breaks ties and orders the rows without a position. Same rules for all repos (D-12).

### Jenkins

- **R-30** Jenkins column: build number and running time (`#412 · 23 min`). The step is not repeated (Status has it). Double-click opens the console in the browser.
- **R-31** Warns when the issue label and the Jenkins build don't match (rules: D-05).
- **R-32** Footer: busy executors / total, queue length, Jenkins response time (latest poll; tooltip: median and maximum over the recent successful polls, failed polls, last success), and the CPU usage of the machine the hub runs on (labelled as such; it is not Jenkins' load unless Jenkins runs there). Explains why bot runs don't start.
- **R-33** Uses the Jenkins-watch logic and its console-log cache; finished logs are downloaded once.

### Pull requests

- **R-40** PR column: PR number once the issue has one; double-click opens it.
- **R-41** Flags: merge conflict, failing CI, code-scanning alerts, unresolved threads, changes requested, comments, merge failed. Also shows: CI running, CI passed, behind base, blocked, unstable, review requested, mergeability pending, draft, untrusted feedback, untrusted PR author, approved, merged. The cell text puts the worst first, with counts and short words (`#123 · conflict, CI failing, 2 alerts, 3 threads, 1 comment`); `CI passed` and `approved` show in the cell text only when no other flag (except `merged`) is present. The tooltip lists every flag with its count and source. Column filter values keep the flag names without counts. Blocked and unstable show whatever the CI state; behind base, blocked and unstable never on a draft. Review requested: the PR waits for a requested reviewer. No auto-merge flag. On a PR without an issue, trusted conversation comments count when newer than the PR's handled mark (right-click **Mark comments handled**), never by the PR author or a `[bot]` login; untrusted comments are ignored. Every displayed PR gets them, whatever selected the row (context rows, All view, pinned / starred, extra labels, PR rows; parent issues are not checked). Same checks as the coordinator's PR-health. The tooltip adds the CI run link, "alerts not checked" when code scanning is off or not accessible, and since when the PR status is unchanged.
- **R-42** Merge in the row's context menu, offered only when the PR is green and mergeable; the Next Action `ready to merge` signals it. Uses the shared merge check of auto-merge (squash, HEAD SHA guard, code-scanning check, review state; no rebase, sets `status-99`). Refuses open review threads, changes requested, or an unreadable review state, with the reason in the status bar.
- **R-43** Rule: with View → Pull requests without issue = **All**, every open PR of a shown repo is visible — in its issue's row, or as a row of its own in the group **Pull requests without issue**, after the issue groups (last under any sort, R-14). Never in both. The submenu offers **Mine** (I am the author, an assignee or a requested reviewer), **All** (default) and **None**; the same choice is on the toolbar ("PRs: Mine / All / None"), kept in sync with the submenu; it is remembered and re-checks the PRs at once. A starred PR (R-100) always gets a row, whatever the choice. A PR row shows Repo, `#` (the PR number; double-click opens the PR), Title (tooltip `for #N` when its branch or closing references name a cached issue of the repo), PR (with a `draft` flag), Assigned to and the optional **Author** column (hidden by default); Status, Session, Jenkins and Tasks stay empty. Next Action: `resolve conflict`, `fix CI`, `merge`, `review` (someone else's unapproved PR), else `waiting for @<author>`. Colours: red for a merge conflict, failing CI, final code-scanning alerts or trusted review feedback (R-46: no issue, so no bot fixes it), dark red for an untrusted PR author or feedback (R-47), no tint for behind base. PR rows show in every view mode and are never greyed. Issue-only actions (open issue, refresh, history, Status double-click) are not offered on PR rows. Row menu on a PR row: **Merge** for a same-repo PR (not from a fork) that is merge-ready, not a draft and not stale (confirm; no label or comment write, the row refreshes and leaves once merged); for a `dependabot[bot]` PR, **Ask dependabot to rebase** (conflict or behind its base) and **Ask dependabot to recreate** (confirm), which post `@dependabot rebase` / `@dependabot recreate`. **Update branch (merge main in)** for a same-repo PR that is not a `dependabot[bot]` PR, is behind its base and not stale (confirm; GitHub merges the base into the branch at the PR's known head SHA, CI runs again, the row's PR health is re-checked). None of them under `--no-launch`. **Mark comments handled** on every PR row: stores the current time as the PR's handled mark on this machine (nothing written to GitHub); from the next PR-health check on, only trusted comments newer than it count. Merge stays unavailable while trusted feedback counts.

### Attention colours

Levels come from the status label's `attention` field in `labels.json`, plus rules in code for PR health, label combinations and mismatches (D-22). The rules cover issue rows and PR rows (R-43).

- **R-45** Yellow: keep an eye on it. Either the bot is fixing something (status 71/72/81/82; on status-10 a merge conflict or failing CI that the coordinator escalates to fix-conflict / fix-ci — only while Launch bot runs for the repo; with Launch bot off the same problem is red, "… — Launch bot is off"), or something small needs a look (e.g. nobody assigned, local work in the session folder, untrusted issue body, sessions unknown, all sub-issues closed). Never on PR rows: no bot acts on a PR without an issue.
- **R-46** Red: needs me, and a known process covers it, so an interactive session opens (review comments → `/pr_comment_triage`). Also a PR row with a merge conflict, failing CI, final code-scanning alerts or trusted review feedback, where no process covers the problem ("no issue, so no bot fixes it").
- **R-47** Dark red: no process covers it, I have to look (label/Jenkins mismatch, several status labels, merge failed, stuck bot label, untrusted PR author or feedback, on issue rows and PR rows).

### Actions

- **R-50** Context menu per row with every action that applies: open issue, open PR, open CI run (rows whose PR cell shows failing CI: an open PR opens `<PR url>/checks`, a branch without an open PR opens the CI run's URL), open console, refresh, merge, hand to bot, assign to me, unassign me, open session, history, dependency chart. **Hand to bot** on a status-10 row offers the one entry matching the coordinator's escalation target: "Hand to bot: resolve merge conflict (→ status-71)", "Hand to bot: fix failing CI (→ status-81)" or "Start review follow-up (→ status-91)". After confirmation it re-reads the issue and runs the coordinator's PR-health check on it inside the shared dispatch lock, so the label written is the one the fresh check picks; while the lock is held it reports "Bot is dispatching — try again in a moment". Hidden and refused under `--no-launch`. **Update branch (merge main in)** on a status-10 row whose PR is behind its base, not stale and has nothing for the bot to fix (no escalation target): after confirmation ("Merge <base> into the branch of PR #N? CI runs again.") GitHub merges the base into the branch at the PR's known head SHA, and the row's PR health is re-checked. No "update with rebase": it would force-rewrite the branch and break its checkouts. Hidden on held rows; hidden and refused under `--no-launch`. **Assign to me** applies to unassigned open rows once the hub knows the current user; it asks for confirmation when assigning can start a session (Launch interactive on for the repo, session-eligible status, row not held). Hidden and refused under `--no-launch`. **Unassign me** applies to open rows where the current user is an assignee (also when others are assigned); no confirmation. The issue's session then becomes ineligible and is removed by the Launch interactive cycle once it is inactive and clean. Hidden and refused under `--no-launch`.
- **R-51** Double-click: issue number → GitHub issue (on a PR row, R-43: the PR); Status cell → quick refresh of that issue; Jenkins cell → console; PR cell → PR.
- **R-52** Issue timeline (History dialog): one row per period, columns Start | Duration | Phase | Who | Details. The current period's duration reads "as of HH:MM" (load time) and is refreshed by rerunning History; the clock stops when the issue is closed and restarts on reopen; a status change while closed has no duration. Phase comes from the label's category (waiting for coordinator, bot working, waiting for human); Who is coordinator, bot (with the build, e.g. `bot · implement #2935`) or human (with the actor). Jenkins builds are child rows of the `bot_busy` period they ran in (step, number, start, duration, result); double-click opens the build's console. The PRs that close the issue (GitHub's closing references into the default branch; open, merged or closed) show as rows `PR #N opened` / `merged` / `closed` at their times; Who is bot inside a `bot_busy` period, otherwise human (with the author only on `opened`); double-click opens the PR. The PR lookup fails on its own. **Copy as text** puts the full timeline on the clipboard. GitHub events, closing PRs and Jenkins builds are fetched only when the dialog opens. Builds are searched back to the issue's first status change, at most the newest 1000; the dialog says when older builds were not loaded. Every issue comment is a row: author, first line; double-click opens it on GitHub; the tooltip shows its first 10 lines. Workflow failure / hand-off / crash comments by trusted authors read `❌ <title> <kind>: <Error, else Reason>` with Who `bot`, and sit under their build when it is loaded, else under the period containing their time, else at top level. Copy as text withholds untrusted bodies (`[untrusted @login] body withheld`). Comments are fetched with the events when the dialog opens and fail on their own. Build rows have a context menu: **Build timeline…** and **Open console**. Build timeline opens a non-modal dialog per build with its workflow phases (start, end, duration, status, nesting by indentation, self-time), pipeline time before the first / after the last phase line, and time "outside phases" between them (rows only from 20 s; the total counts every gap). Nothing is loaded until the entry is clicked; clicking it again reloads and raises the same dialog. Phases come from the build's archived `mcp_coder_*.jsonl` logs, else the console; the dialog names the source. It says so when there are no phase lines, and for a running build that the log file is archived when the build ends. The dialog also lists the build's LLM steps from the hub user's MLflow store (`[mlflow] tracking_uri`, also when `enabled = false`; runs found by their `ci.job_name` / `ci.build_number` tags), each under the innermost phase containing its start, else at top level, with start, end, duration, status (`no end time` for a step without an end) and its tool calls one level deeper. When the LLM steps are loaded, LLM time is left out of phase self-time and of the holes between phases, which then read "outside phases and LLM". The LLM part fails on its own and shows a greyed reason (MLflow not configured, store not SQLite, DB missing / locked / unreadable, no runs for the build with the store path, unreadable artifacts with the artifact path). A hub on another machine than the executor needs a shared MLflow store. **Copy as text** copies the build timeline too.
- **R-53** Dependency chart (right-click an issue row whose work group has at least two ranked members): a non-modal window per work group, built from the current snapshot. Requests: when the chart opens, per open epic of the group 1 issue fetch + at least 1 sub-issue page (30 sub-issues per page), for the titles of its closed sub-issues; none while the rate limit pauses polls. No Jenkins request. Recomputing per snapshot makes no request. Rows in the main view's default order and nesting; a member not shown in the main view sits under its sub-issue parent (the same parent choice as the tree, R-12); a column sort clicked in the main view is not followed. Parents as summary bars over their children's steps. A Status column, identical to the main view's (text and chip); one column per step (1 issue = 1 step): issues without an open blocker among the group's ranked issues sit at step 1, each blocked issue one step after its latest blocker; blockers outside the group, count-only blockers and parent blockers add no step. One arrow per blocker → blocked link, dashed when an end is a parent. Bar fill = state: in progress blue, waiting grey striped, error / needs action red, needs attention yellow, done pale green, other neutral grey; precedence done > red > yellow > waiting > in progress > other. A short reason in the bar where it fits (the first attention reason, `waiting for #N`, `your turn`). Critical path = thick double outline (dark inside, orange outside), bold bar text (the row label stays normal) and `◆` before the row label. Cycles (also through parents) are outlined in purple, marked and listed, not drawn; links at a parent without a bar are listed as text; outside blockers are listed. **Show done** (default on): closed sub-issues of the group's open epics, greyed with `✓`, in a Done lane, after their epic's open subtree; the epic row shows `(d/t)`. Legend; light and dark theme; follows the hub zoom and new snapshots ("group no longer open" note when the group is gone); double-click opens the issue. The window opens at its content size, clamped to the screen; neither size nor Show done is remembered.

### Repos and toggles

- **R-60** Repo settings dialog: one row per configured repo, checkboxes Show, Launch interactive, Launch bot. Show off = paused, no polling; the Launch toggles act only on shown repos (one rule for both, D-28). All three default on. Launch bot is unticked and disabled, with the reason as tooltip, for a repo without `executor_job_path` unless it is saved on. Remembered between runs.
- **R-61** Global toggles **Launch interactive** and **Launch bot**, next to the filters.
- **R-62** Launch interactive: starts interactive sessions and cleans up unused folders (today's `vscodeclaude launch`). Can be paused.
- **R-63** Launch bot: does the coordinator's job (poll issues, start Jenkins jobs, check PRs). Three modes: hub only; scheduled `mcp-coder coordinator --all` only (hub closed or Launch bot off); both. A dispatch lock shared with `mcp-coder coordinator` stops an issue being dispatched twice. In "both" mode the scheduled job dispatches every configured repo, whatever the hub's per-repo Launch bot toggles say.
- **R-64** The dialog shows the repo's `auto_merge` setting read-only.
- **R-65** Force-delete a session folder (from #772), with confirmation.
- **R-66** Menu items "Open config" and "Run verify".

### Refresh

- **R-70** Shares the issue cache with the CLI commands; regular poll per repo.
- **R-71** Quick refresh of one issue: on double-click of its Status cell, and when its Jenkins build finishes.
- **R-72** Labels the hub writes itself update the cache directly, no re-read.
- **R-73** Force incremental and full cache refresh (from #772).
- **R-74** Jenkins is polled every few seconds with one request for all running and recent builds.

### Logs

- **R-80** The hub writes a log file (rotating) in the user app data folder.
- **R-81** Simple log view in the window: recent lines of the hub's own log, filter by level, copy selection, "Open log file".
- **R-82** Log level can be changed at runtime.
- **R-83** Each launch (session or bot dispatch) logs one line with issue, action and outcome, so the log answers "what did the hub do while I was away".

### Labels

- **R-90** Label `Epic`, an ignore label; it replaced `Overview` (removed in Phase 2). Its `labels.json` entry carries `"epic": true` (D-20); the hub finds epics by that flag, and treats any issue with sub-issues as a parent too. An epic-flagged issue without sub-issues is an ordinary issue: no group, no progress.

### Background use and extras

- **R-100** Pinned and starred. **Pinned:** never-closed issues (e.g. per-repo structure-update issues) marked by a pinned label (a hub label flagged `"pinned": true`, default `pinned`), always listed, on every machine. Kept small. Title shows `📌 `. **Starred:** this machine only, without a GitHub write: row menu **Star** / **Unstar** (also on PR rows, R-43; Star is offered whenever the row is not starred, pinned rows included), View → **Star an issue…** (Ctrl+Shift+F) for an issue that isn't shown (number, `repo#N`, `owner/repo#N` or issue URL, looked up in the cache); a closed issue leaves the list after the next full refresh. Title shows `★ `; a row both pinned and starred shows `📌 ★ title`. View → **Pinned & starred group** (checkable, default on): on, pinned and starred rows are listed in the Pinned & starred group, first, and pass every Show button; off, there is no such group and these rows stay in their work group or the Pull requests without issue group and follow the Show buttons like any row — none is dropped for being only pinned or starred.
- **R-111** Label groups: View → **Label groups…** opens a checklist of the labels on the cached issues of the shown repos (`status-*` labels left out) plus the ones already chosen; the choice is remembered. Every open issue carrying a chosen label is listed, in every view mode; the Show buttons and column filters apply to it as to any row. An issue listed anyway stays in its normal group; one listed only for its label goes into a group **Label: <name>** (the first chosen label it carries), placed right after Pinned & starred and kept there under any sort (R-14). Such rows are context rows like pinned and starred ones (no next action, greyed under highlight Active). In View All every open issue is listed anyway, so the label groups stay empty. With the Pinned & starred group off, a row listed only as pinned or starred and for a chosen label goes into its label group. An optional **Labels** column, hidden by default, lists an issue's labels without the `status-*` ones (blank on PR rows); it is sortable and filterable.
- **R-112** Security alerts: open Dependabot, secret-scanning and code-scanning alerts on the default branch of every shown repo. Footer segment `🛡 N alerts in M repos` (`N+` when a kind has more than one page), red when a repo has a critical or high alert or a secret, else yellow; hidden when no shown repo has an open alert. Colour and counts come from GitHub's per-severity counts, never from the few stored alerts. The tooltip lists the repos (worst first, at most 10), unreadable kinds, the oldest read time (`checked HH:MM`) and "click for the list". Clicking the segment, or View → **Security alerts…**, opens one non-modal dialog (opening it again reuses and raises it): a sortable table Repo | Kind | Severity | Title | Link (Severity sorts most severe first), one filter field over all cells, double-click opens the alert (a `+N more` row opens the kind's Security tab). An unreadable kind is a `not readable: <reason>` row, never a count of 0; a repo whose last read failed keeps its previous alerts, with a `refresh failed: <reason>` row. Fetch timing: one read at hub start (through the cache shared with the coordinator, so a fresh entry costs no request); after that only Shift+F5 or the dialog's **Refresh** reads again (forced). Opening the dialog makes no GitHub request. A rate limit keeps the old alerts and the dialog shows `refresh failed: rate-limit pause`.
- **R-101** Repo settings dialog: link to the repo on GitHub.
- **R-102** Chore issues per repo, found by a configurable label.
- **R-103** "Verify" per repo: runs `mcp-coder verify` for that repo, in the repo's folder (D-19).
- **R-104** "Open session" per repo without an issue, in the repo's folder (D-19). Without `local_path`: a session in a folder under `workspace_base`, prepared like an issue session. With `local_path`: only opens VS Code on the user's own clone.
- **R-105** Tray icon and desktop notification when a row turns red or dark red, so the hub can run minimised. The tray counts the red and dark-red non-context rows the window lists (after the Show toggles and column filters; rows in collapsed groups included). The tray icon is the hub's mark in grey; a badge in place of the `_` shows the worst level: a yellow dot; red / dark red with the count of red and dark-red rows (issues + PRs; `9+` up to 24 px, `99+` from 32 px), a dot in the level colour when that count is 0; no badge (the grey `_`) when nothing needs attention. The tooltip keeps the exact counts and reads "N issues, M PRs need attention" (or "nothing needs attention") plus the top reasons. Label-only group headers show the worst level of their non-context rows as tint and "· k need attention" in the text, with one tooltip line per such row (at most 10, then "…and K more").
- **R-106** Analysed, awaiting blocker: status `status-01b:analysed-awaiting-blocker` between 01 and 02 (D-23; `/approve` targets D-09). The status is about incoming code changes: an issue analysed while it has an open native "blocked by" link is parked there instead of going to 02, by `/issue_approve` / `/issue_analyse_supervisor` and the `/approve` comment, and by the dispatch filter for a natively blocked `status-02` issue. An ignore label (`blocked`, `wait`, `Epic`) keeps today's meaning: skipped, never parked, no re-analysis. While blocked: no bot run, no session. When the last open blocker closes, a session re-runs `/issue_analyse_supervisor` against the merged code and approves to 02. The hub shows parked issues as "on hold: blocked by #N", with the why-line "re-analysis once it closes".
- **R-108** Per-column Excel-like filters (custom header).
- **R-109** GitHub rate-limit budget in the footer; poll intervals stretch when it runs low.

### Phase 3

- **R-107** IDE and assistant per session: a global setting with a per-repo override. Waits for a second IDE or assistant (e.g. iCoder, Copilot CLI); the same step adds the IDE / assistant lookup table (D-06).
- **R-110** Tasks column, hidden by default (R-14): for every issue with at least one checkbox (`- [ ]` / `- [x]`) in its body, open and total tasks (e.g. "5 open / 12"); empty otherwise. Counted from the cached body, no extra GitHub call. Useful for task-list issues such as the general chore list #544.

## 7. Non-functional requirements

- **N-01** The UI thread never waits on GitHub, Jenkins or the file system; a slow or failing source greys its cells, it doesn't freeze the window.
- **N-02** GitHub calls stay within the rate limit with all repos shown; Jenkins (local, not rate-limited) carries the high-frequency polling.
- **N-03** All decision logic is UI-free and unit-tested; the UI layer only renders and calls. A Textual UI over the same core must stay possible.
- **N-04** PySide6 is an optional extra; the CLI install stays light, and `mcp-coder hub` without it fails with an install hint (D-10).
- **N-05** One hub instance per user.
- **N-06** Windows first (today's vscodeclaude is Windows-centric); nothing in the core may assume Windows.

## 8. Out of scope

- Browsing and editing issues (GitHub does that).
- Editing `config.toml`.
