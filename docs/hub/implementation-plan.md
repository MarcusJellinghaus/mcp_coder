# Hub — implementation plan

Status: draft. Written as the body of the future epic issue (skeleton from the Issue Drafting process). Each step becomes one issue: mcp_coder steps as GitHub sub-issues, mcp-workspace steps in their repo with a first-line link back. Issues are medium-sized; each leaves something usable.

---

**Epic: one hub window replaces vscodeclaude and the coordinator**

Status: not started — design docs under review.

## Purpose

Today active work is spread over `vscodeclaude status` (a one-shot table in a `.bat` loop), the scheduled coordinator job and the Jenkins UI. After this epic:

1. One window shows every active issue with its status, Jenkins build, PR state and work group, and says what needs me.
2. Interactive sessions and bot runs start from it; the scheduled coordinator job becomes optional.
3. Jenkins and GitHub are opened only to dig into a failure or edit an issue.

Trigger: brainstorm of 2026-12-04; supersedes #772. Design: [requirements.md](requirements.md), [architecture.md](architecture.md), [mcp-workspace-improvements.md](mcp-workspace-improvements.md), [open-decisions.md](open-decisions.md).

## Built for parallel work

- **Wave 0** has no dependencies: groundwork in mcp_coder, mcp-workspace changes and the pre-discussed label run side by side.
- **H1** (hub skeleton) is the one bottleneck. It defines the extension points (architecture: fact sources, row-assessment contributors, column specs, action registry, footer segments).
- **Wave 2** steps each add their own modules plus one registration line, so up to nine issues can be implemented at the same time.
- Shared files and who touches them: `labels.json` (G4, S1), `pyproject.toml` (H1 only), hub registration lists (one line per feature step), `hub.json` (each feature owns its own top-level key).
- mcp-workspace steps end with a release; the mcp_coder step that needs them bumps the dependency.

```mermaid
flowchart LR
    subgraph W0["Wave 0 — no dependencies"]
        G1 & G2 & G3 & G4 & G5 & W1 & W2 & W3 & S1
    end
    G2 --> H1
    subgraph W2a["Wave 2 — after H1"]
        F1 & F2 & F3 & F4 & F5 & F6 & F7 & F8 & F14
    end
    H1 --> F1 & F2 & F3 & F4 & F5 & F6 & F7 & F8 & F14
    G1 & W2 --> F4
    G3 --> F3
    G5 --> F2
    G4 & W1 --> F5
    W1 --> F7
    W3 --> F14
    subgraph W3a["Wave 3"]
        F9 & F10 & F11 & F12 & F13
    end
    F3 & F7 --> F9
    F2 & W3 --> F10
    F3 --> F11
    F1 --> F12
    F5 & S1 --> F13
    subgraph P2["Phase 2"]
        P1 & P2x[P2] & P3
    end
    F1 --> P1
    F4 --> P2x
    G4 --> P3
```

## Implementation order

### Wave 0 — start now, all in parallel

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| G1 | — | mcp_coder | — | Coordinator logic moved from `cli/commands/coordinator/{core,commands}.py` to `workflows/coordinator`; CLI is a thin wrapper. No behaviour change. |
| G2 | — | mcp_coder | — | vscodeclaude cache building and launch orchestration moved from `cli/commands/coordinator/commands_vscodeclaude.py` into `workflows/vscodeclaude`. No behaviour change. |
| G3 | — | mcp_coder | — | `pr_health`: read-only `assess_pr()` returning a `PrHealth` (conflict, CI, alerts, feedback, mergeable); escalation built on it. No behaviour change. |
| G4 | — | mcp_coder | — | `Epic` label with `"epic": true` (also on `Overview`); loader exposes ignore-label metadata (name, colour, description, epic); `gh-tool define-labels` creates it. Usable for new epics at once. |
| G5 | — | mcp_coder | — | `jenkins_operations`: executor / queue summary, one multi-job query for running and recent builds, console-log cache and label-from-log parser moved down from `jenkins_tools` (Jenkins watch keeps working on top). |
| W1 | — | mcp-workspace | — | W-1 links in the issue cache (blocked-by / blocking refs, sub-issues of epics) and W-3 refresh one issue. `issue_view` and `coordinator issue-stats` can show the refs. |
| W2 | — | mcp-workspace | — | W-2 file lock on cache writes. Removes "last writer wins" for today's CLI too. |
| W3 | — | mcp-workspace | — | W-4 rate-limit budget and W-5 label timeline. |
| S1 | — | mcp_coder | — | Pre-discussed status, part 1: label (D-09), a sibling of `/issue_approve` to set it, coordinator and vscodeclaude treat it as waiting on a human. Usable in epics before the hub exists. |

### Wave 1 — the bottleneck

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| H1 | — | mcp_coder | G2 | **Hub skeleton and status board.** `mcp-coder hub`, `hub` extra, import contracts, `hub.core` engine (threads + callback), snapshot, extension points, `hub.json`, issue-cache source, flat table (Issue, Title, Repo, Status coloured with tooltip, Next Action with why-tooltip), Show bot / human / unassigned filters, sort remembered, last-fetch time, manual and full refresh, Open config / Run verify, log file, single instance. Replaces `vscodeclaude status`. |

### Wave 2 — after H1, all in parallel

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| F1 | — | mcp_coder | H1 | **Launch interactive.** Global and per-repo toggle, repo settings dialog (Show, Launch interactive, read-only `auto_merge`), launch + cleanup cycle, force-delete folder, IDE / assistant setting (global, per-repo override), one log line per launch. The `.bat` loop can go. |
| F2 | — | mcp_coder | H1, G5 | **Jenkins.** Jenkins column (`#412 · 23 min`, console on double-click), mismatch warning (D-05), footer (executors, queue, CPU), refresh of an issue when its build finishes (falls back to the next poll until W1 lands). Jenkins no longer needs to be open. |
| F3 | — | mcp_coder | H1, G3 | **PRs and attention.** PR column with flags and states, attention colours yellow / red / dark red. |
| F4 | — | mcp_coder | H1, G1, W2 | **Launch bot.** Global and per-repo toggle, coordinator cycle in the hub, dispatch lock taken by the hub and by `coordinator run`, one log line per dispatch, written labels go straight to the cache. The scheduled job becomes optional. |
| F5 | — | mcp_coder | H1, G4, W1 | **Work groups.** Tree by epic and blocked-by chain across repos, hold marker with reasons from `ignore_labels` and links, blocked-by / blocking tooltip, epic progress, next in epic, priority sort (D-12), filtered members (D-04). |
| F6 | — | mcp_coder | H1 | **Log view.** Recent lines, level filter, copy, open log file, runtime level change. |
| F7 | — | mcp_coder | H1, W1 | **Row actions.** Context menu from the action registry, double-click mapping (issue, Status → quick refresh, PR, console), quick refresh of one issue. |
| F8 | — | mcp_coder | H1 | **Column filters.** Excel-like filter per column header. |
| F14 | — | mcp_coder | H1, W3 | **Rate-limit budget.** Footer segment; GitHub polls stretch when the budget runs low. |

### Wave 3

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| F9 | — | mcp_coder | F3, F7 | **Merge button** on a green, mergeable PR via `workflow_steps/merge.py`; writes `status-99` to the cache. |
| F10 | — | mcp_coder | F2, W3 | **Issue history view.** Timeline of status changes and builds. |
| F11 | — | mcp_coder | F3 | **Background use.** Tray icon with a count, desktop notification when a row turns red or dark red, favourites via a label. |
| F12 | — | mcp_coder | F1 | **Per-repo extras** in the settings dialog: GitHub link, chore issues by a configurable label, Verify, open session without an issue. |
| F13 | — | mcp_coder | F5, S1 | **Pre-discussed status, part 2.** Hub shows it as waiting while blocked and reopens a session when the blocker merges. |

### Phase 2 — retire the old paths

| Step | Issue | Repo | Depends on | Delivers |
|---|---|---|---|---|
| P1 | — | mcp_coder | F1 | Remove `coordinator vscodeclaude` (+ `status`) and the `.bat` loop. |
| P2 | — | mcp_coder | F4 | Remove the scheduled `coordinator run`, or replace it with `mcp-coder hub --headless`. |
| P3 | — | mcp_coder + all repos | G4 | Remove the `Overview` label once every repo's epics carry `Epic`. |

## Requirement coverage

| Requirement | Step |
|---|---|
| R-01, R-02, R-03, R-10, R-11, R-14, R-15, R-16, R-66, R-70, R-73 | H1 |
| R-04, R-12, R-13, R-20, R-21, R-22, R-23 | F5 |
| R-30, R-31, R-32, R-33, R-74; R-71 (build finished) | F2 (data layer G5) |
| R-40, R-41, R-45, R-46, R-47 | F3 (data layer G3) |
| R-42 | F9 |
| R-50, R-51; R-71 (double-click) | F7 (W1 for one-issue refresh) |
| R-52 | F10 (W3) |
| R-60, R-61, R-64: Show, Launch interactive, dialog | F1 |
| R-60, R-61: Launch bot | F4 |
| R-62, R-65, R-107 | F1 |
| R-63 | F4 (W2) |
| R-72 | F4, F9 |
| R-80 | H1 |
| R-81, R-82 | F6 |
| R-83 | F1, F4 |
| R-90 | G4 |
| R-100, R-105 | F11 |
| R-101, R-102, R-103, R-104 | F12 |
| R-106 | S1, F13 |
| R-108 | F8 |
| R-109, N-02 | F14 (W3) |
| N-01, N-03, N-04, N-05, N-06 | H1 (contracts and engine), kept by every step |

## Open decisions per step

| Decision | Settled in the analysis of |
|---|---|
| D-04 filtered members of a work group | F5 |
| D-05 mismatch rules | F2 |
| D-09 pre-discussed label name and number | S1 |
| D-12 priority levels | F5 |

## Branching

No epic branch; every step targets `main` and is safe to merge alone. The hub counts as released when Wave 3 is merged.

## Done when

- [ ] `vscodeclaude status`, the `.bat` loop and the scheduled coordinator job are no longer needed day to day.
- [ ] Hub and `coordinator run` can run alone or together without double dispatch.
- [ ] A failing build, a red PR, a blocked issue and an epic's progress are visible without opening Jenkins or GitHub.
- [ ] Every requirement in [requirements.md](requirements.md) is covered by a merged step.

## Out of scope

Browsing, editing and assigning issues (GitHub); editing `config.toml` (by hand).
