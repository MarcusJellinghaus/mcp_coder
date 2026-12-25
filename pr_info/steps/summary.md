# Summary — #1937 Hub: Jenkins links, Refresh PR, macOS buttons, New session menu, icons, Jenkins connection, old-session message

Six hub improvements, implemented as nine steps; each step is one commit
(tests + implementation + docs of that step). Step 6 depends on step 5: it uses
`paint_square`, `paint_mark` and `MARKS` from `hub/ui/icon.py`, so step 5 must come
first. The other steps do not depend on each other.

| Step | Topic | Issue section |
|---|---|---|
| 1 | Build links use the configured Jenkins server | 1 |
| 2 | Row action "Refresh PR" | 2 (Refresh PR) |
| 3 | Readable toolbar button text (light/dark) | 2 (macOS buttons) |
| 4 | Toolbar button "New session ▾" | 3 |
| 5 | App icon (window, taskbar) | 4 (app icon) |
| 6 | Tray icon with badge | 4 (tray icon) |
| 7 | Jenkins response time in the footer; CPU labelled local | 5 |
| 8 | Next Action: open session meets a failure status | 6 (open-session table) |
| 9 | Next Action: closed window that the cycle will not reopen | 6 (closed-window table) |

## Architectural / design changes

- **Build URLs are built, not copied (step 1).** `BuildInfo.url` becomes
  `<configured base_url><job_url_path(job_path)>/<number>/` for every `JenkinsClient` method
  that returns `BuildInfo`. The pure helpers `parse_build` / `flatten_builds`
  (`jenkins_operations/builds.py`) take the base URL as a parameter; the client passes
  `self.base_url`. `JobStatus.url` and `get_job_url` keep the URL Jenkins reports.
- **Refresh PR is a second action in `refresh_issue.py` (step 2).** It reads nothing itself:
  its result forces and refreshes the `pr_health` source for the PR row's key, which already
  bypasses the caches of forced PR rows.
- **Toolbar text colour is explicit (step 3).** `chrome.py` adds `:enabled` rules whose
  text colour is black or white from the lightness of the button background (`Button`
  unpressed, `Mid` pressed). The disabled look and the green switch rule are unchanged.
- **New session menu (step 4).** A `QPushButton` with a `QMenu` in the toolbar, before the
  spacer. The menu is filled on `aboutToShow` from the repos of the last snapshot
  (`HubSnapshot.repos` = the shown repos), so the UI thread reads no file. Picking a repo
  runs the existing `open_repo_session` action. Enabled = not `--no-launch` and at least
  one shown repo; updated on each snapshot.
- **One new UI module for icons (steps 5, 6).** `hub/ui/icon.py` draws every size on its
  own with `QPainter` shapes (no system font): `app_icon()` and `tray_icon(level, count)`,
  each one `QIcon` holding all sizes. `tray.paint_icon` keeps its signature and delegates to
  `tray_icon`; `app.py` uses `app_icon()`.
- **Jenkins poll timing without engine changes (step 7).** The `jenkins` source times
  `get_executor_summary`, keeps the last 30 polls itself (`None` = failed poll, i.e. any
  exception in the poll, which is what makes the footer say `Jenkins unreachable`), clears
  them when the client is rebuilt, and publishes a reference to that live history
  (`PollHistory`) in a new field `JenkinsExecutors.polls`. A failed poll is appended to
  the same object before the exception propagates; the engine keeps the last published
  value on failure, so the footer reads the current history, failed polls of the outage
  included, while Jenkins is unreachable: the tooltip shows the error and, below it, the
  current statistics. `PollHistory.values` is an immutable tuple swapped as a whole, so
  the reader always sees a consistent history. The footer computes latest / median /
  max / failed count; the time of the last success is the engine's existing
  `SourceState.last_ok`. Median and maximum are taken over the successful polls; failed
  polls are counted separately.
- **Next Action texts only (steps 8, 9).** `_superseded_action` gets the two "new problem"
  texts for a failure status; a new helper `_closed_stale_action`, called by
  `_session_action` just before `if reopenable:`, gets the "old session blocks" text and
  the existing `session skipped` text before `reopens automatically`. No change to what
  the hub closes, reopens or starts.

## Decisions taken in this plan

| Topic | Decision |
|---|---|
| Statistics during an outage | Current statistics, failed polls included, from the source's live `PollHistory` (no engine hook); see step 7 |
| Median / max | Over successful polls; failed polls counted as "k of n failed" |
| "New session ▾" | Button text `New session`; the ▾ is the menu indicator Qt draws for a button with a menu |
| First "new problem" text | Also requires the session to be stale (`IssueState.is_stale`): only then is the status one a session is started for, and the issue assigned |
| Launch interactive off + failure status | The failure texts return before `SUPERSEDED_OFF_WHY` is added |
| Mutable `PollHistory` in the snapshot | Deliberate exception to the immutable-snapshot rule, documented in `architecture.md` and `data-model.md` (step 7): a failed poll cannot publish a new value, so the footer reads the source's live history during an outage |
| Ignore-labelled issue (`is_blocked`) in a failure status, open session | Known gap: `is_stale` is not computed for label-blocked issues, so the hub cannot tell whether the status changed since the session started; the row keeps `continue in VS Code` (as today) instead of `new problem — type /check_branch_status <N> in the session`. Question for the issue author: accept this, or show the text for every label-blocked failure status? |

## Files created or modified

Created:
- `src/mcp_coder/hub/ui/icon.py` — app and tray icon drawing (steps 5, 6)
- `tests/hub/ui/test_icon.py` (steps 5, 6)
- `tests/hub/core/assess/test_next_action_old_session.py` (steps 8, 9)

Modified (source):
- `src/mcp_coder/jenkins_operations/builds.py`, `src/mcp_coder/jenkins_operations/client.py` (step 1)
- `src/mcp_coder/hub/core/actions/refresh_issue.py`, `src/mcp_coder/hub/core/actions/__init__.py` (step 2)
- `src/mcp_coder/hub/ui/chrome.py` (step 3)
- `src/mcp_coder/hub/ui/window_chrome.py`, `src/mcp_coder/hub/ui/main_window.py` (step 4)
- `src/mcp_coder/hub/ui/app.py` (step 5)
- `src/mcp_coder/hub/ui/tray.py` (step 6)
- `src/mcp_coder/hub/core/sources/jenkins.py`, `src/mcp_coder/hub/core/footer/jenkins.py` (step 7)
- `src/mcp_coder/hub/core/assess/next_action.py` (steps 8, 9)

Modified (tests):
- `tests/jenkins_operations/test_builds.py`, `tests/jenkins_operations/test_client_builds.py` (step 1)
- `tests/hub/core/actions/test_pr_row_actions.py`, `tests/hub/core/actions/test_refresh_issue.py` (step 2)
- `tests/hub/ui/test_chrome.py` (step 3)
- `tests/hub/ui/test_window_chrome.py` (step 4)
- `tests/hub/ui/test_tray.py` (step 6)
- `tests/hub/core/sources/test_jenkins.py`, `tests/hub/core/footer/test_jenkins.py` (step 7)
- `tests/hub/core/assess/next_action_rows.py` (step 9), `tests/hub/test_real_data_probe.py` (steps 8, 9)

Modified (docs):
- `docs/hub/architecture.md` (steps 2, 7)
- `docs/hub/requirements.md` R-32 (step 7), R-105 (step 6)
- `docs/hub/data-model.md` (steps 7, 8, 9)
- `docs/hub/data-inventory/snapshot-footer.md` (step 7)
- `docs/hub/data-inventory/row-view.md` (steps 8, 9)

## Not in scope

Reopening or replacing old sessions automatically; dev containers; any change to
`JobStatus.url` or `JenkinsClient.get_job_url`.
