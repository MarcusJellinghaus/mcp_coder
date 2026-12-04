# Hub — implementation plan

Status: draft. Written as the body of the future epic issue (skeleton from the Issue Drafting process). Each step becomes a sub-issue; same-repo steps as GitHub sub-issues, mcp-workspace steps listed here with a link back.

---

**Epic: one hub window replaces vscodeclaude and the coordinator**

Status: not started — design docs under review.

## Purpose

Today, active work is spread over `vscodeclaude status` (one-shot table in a `.bat` loop), the scheduled coordinator job and the Jenkins UI. After this epic:

1. One window shows every active issue with its status, Jenkins build and PR state, and says what needs me.
2. Interactive sessions and bot runs are started from it.
3. Jenkins never needs to be opened except to read a failing console.

Trigger: brainstorm of 2026-12-04; supersedes #772.

## Implementation order

Phase 1 — the hub runs next to today's CLI commands.

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| 0a | — | mcp_coder | — | Coordinator logic moved from `cli/commands/coordinator/{core,commands}.py` to `workflows/coordinator`; CLI becomes a thin wrapper. No behaviour change. |
| 0b | — | mcp_coder | — | vscodeclaude launch / cache orchestration moved from `cli/commands/coordinator/commands_vscodeclaude.py` into `workflows/vscodeclaude`. No behaviour change. |
| 0c | — | mcp_coder | — | `pr_health`: read-only `assess_pr()` split from escalation; coordinator unchanged. |
| 0d | — | mcp_coder | — | `Epic` label in `labels.json` (ignore label, like `Overview`); `gh-tool define-labels` creates it; Issue Drafting process note updated. |
| 1a | — | mcp-workspace | — | W-1: parent, sub-issue counts and blocker / blocking refs in the issue cache. |
| 1b | — | mcp-workspace | — | W-3: refresh one issue in the cache. |
| 1c | — | mcp-workspace | — | W-2: file lock on cache writes. |
| 1d | — | mcp_coder | — | `jenkins_operations`: executor / queue summary, multi-job running-builds query; console-log cache shared with Jenkins watch. |
| 2 | — | mcp_coder | 0a, 0b | **Read-only hub.** `mcp-coder hub`, `hub` extra, import contracts, `hub.core` engine with the issue-cache poller and snapshot, PySide6 window: flat table (Issue, Title, Repo, Status coloured with tooltip, Next Action with why-tooltip), Show bot / human / unassigned filters, sort remembered, double-click opens the issue, log file and log view, last-fetch time, manual refresh. Replaces `vscodeclaude status`. |
| 3 | — | mcp_coder | 2, 1d | Jenkins column (build, running time, console link, mismatch warning) and footer (executors, queue, CPU). |
| 4 | — | mcp_coder | 2, 0c | PR column and attention colours (yellow / red / dark red). |
| 5 | — | mcp_coder | 2 | **Launch interactive** toggle and repo settings dialog (Show, Launch interactive); force-delete folder. Replaces the `.bat` loop. |
| 6 | — | mcp_coder | 2, 0a, 1c | **Launch bot** toggle (per repo too) with the dispatch lock; `coordinator run` takes the same lock. |
| 7 | — | mcp_coder | 2, 1a | Work groups tree, blocked marker and tooltip, epic progress, "next in epic", priority sort. |
| 8 | — | mcp_coder | 4, 1b | Context menu with all actions; Merge button via `workflow_steps/merge.py`; quick refresh (double-click Status, build finished). |
| 9 | — | mcp_coder | 3 | Issue history view (label timeline + builds). Optional mcp-workspace W-5. |

Phase 2 — retire the old paths.

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| 10 | — | mcp_coder | 5, 6 | Remove `coordinator vscodeclaude` (+ `status`) and the `.bat` loop; decide D-01 for `coordinator run`. |
| 11 | — | mcp_coder + all repos | 0d | Remove the `Overview` label after every repo's epics carry `Epic`. |

Later (not in this epic): pre-discussed status (D-09), notifications (D-07), favourites (D-11), per-column filters, per-repo extras in the settings dialog (verify, open session without issue, chore label).

Parallel tracks: 0a–0d and 1a–1d don't depend on each other. After step 2, steps 3, 4, 5 can run in parallel.

## Open decisions

See [open-decisions.md](open-decisions.md). Needed before:

- step 2: D-02, D-03, D-10, D-14, D-18
- step 3: D-05
- step 6: D-01
- step 7: D-04, D-13, D-17

## Branching

No epic branch; every step targets `main` and is safe to merge alone.

## Done when

- [ ] `vscodeclaude status` and the `.bat` loop are no longer used day to day.
- [ ] Bot runs are started from the hub (or the headless path from D-01) without double dispatch.
- [ ] A failing build, a red PR and a blocked issue are visible in the hub without opening Jenkins or GitHub.

## Out of scope

Issue browsing and editing (GitHub), config editing (by hand), Excel-like column filters.
