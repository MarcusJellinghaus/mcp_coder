# Hub — data model

Status: draft. Requirements: [requirements.md](requirements.md) (`R-nn`, `N-nn`). Design: [architecture.md](architecture.md). Decisions: [open-decisions.md](open-decisions.md) (`D-nn`). Steps: [implementation-plan.md](implementation-plan.md), [issues/](issues/README.md).

The hub is a list of issues. Every fact the hub shows hangs off one issue, under one key, from one source, with one timestamp. This document fixes those entities, their keys, where each field comes from, who writes it and how a row view is derived from it — before any hub code exists.

**Markers.** "(verified)" = checked in code on 2026-12-05 (mcp_coder `main` as on branch `docs/hub-design`; mcp-workspace `origin/main`). "(planned: Xn)" = added by step Xn. No marker = proposal of this document.

**Abbreviations in the tables.**

| Kind | Values |
|---|---|
| Source | `GH issue` (issue REST API), `GH PR` (PR / CI / code-scanning / review APIs), `GH GraphQL`, `Jenkins` (JSON API), `log` (console log text), `sessions file`, `git` (in the session folder), `OS` (processes, window titles), `labels.json`, `config.toml`, `hub.json`, `derived` |
| Cached where | `issue cache` (`<app data>/mcp_coder/coordinator_cache/<host>_<owner>_<repo>.issues.json`, verified), `PR slots` (same folder, `….prs.json`, verified), `branch cache` (`….branches.json`, verified), `log cache` (planned: G5), `sessions file` (`coordinator_cache/vscodeclaude_sessions.json`, verified), `memory` (lost on restart) |
| Written by | `human` (on GitHub or by hand), `bot` (coordinator dispatch / PR-health escalation / Jenkins workflow), `skill` (`/issue_approve` etc.), `hub` (a hub action or cycle), `vscodeclaude` (launch / cleanup, from CLI or hub cycle), `—` (nobody: derived or read-only) |
| Shown as | column name, `tooltip` (of the named column), `detail` (F10 history view / repo dialog), `footer`, `not shown` |

## 1. Identity keys

| Key | Type | Value | Used by | Notes |
|---|---|---|---|---|
| `RepoName` | `str` | `[coordinator.repos.<name>]` section name | config.toml, Jenkins display names (`build_jenkins_label(repo_name, "#n", workflow)`, verified), `hub.json` `repos.<name>`, `RowView.repo_name` (H1) | Renaming a section orphans its `hub.json` toggles and breaks the build → issue mapping of older builds. |
| `RepoFullName` | `str` | `"owner/repo"` = `RepoIdentifier.from_repo_url(repo_url).full_name` (verified) | issue cache (one file per repo), sessions file `repo` (verified), MW1 `IssueRefData.repo_full_name`, `cached_issues_by_repo` (verified) | GitHub names are case-insensitive; key comparisons casefold (G-12). Host is not in the key: one GitHub host assumed (`RepoIdentifier.hostname` exists, verified). |
| `IssueKey` | `tuple[RepoFullName, int]` | `(full_name, number)` | everything per issue (H1 `IssueKey`) | The cache's own key is `str(number)` inside the per-repo file (verified); the repo comes from the file. |
| `PrKey` | `tuple[RepoFullName, int]` | `(full_name, pr_number)` | PR facts | PR cache keys results by `str(pr_number)` per repo file (verified). |
| `BuildKey` | `tuple[str, int]` | `(job_path, number)` | Jenkins facts, log cache, `changed_builds` (planned: G5) | `job_path` = Jenkins `fullName` (verified `BuildInfo.job_path`). |
| `SessionKey` | `str` | absolute `folder` path | sessions file, `build_assessments` result dict (verified) | Session → issue via `(repo, issue_number)` (verified). |
| `GroupKey` | `IssueKey` | the header issue (epic, else chain head) | grouper (F5) | Single issues are groups of one. |
| `LabelId` | `str` | `internal_id` in `labels.json` (verified) | code rules (F3, F13 read by id, D-09) | GitHub sees only `name`; code matches by id, data by name. |

**Repo registry** (proposal, `hub/core/repos.py`): one immutable `RepoRef(name, full_name, repo_url, executor_job_path, order, auto_merge, …)` per configured repo, built once from config.toml, with lookups `by_name`, `by_full_name` (casefolded). Every source maps its own spelling through it; nothing else converts between the three spellings.

## 2. Entities and relationships

```mermaid
classDiagram
    direction LR
    class Repo {
      name
      full_name
      executor_job_path
      toggles (hub.json)
    }
    class Issue {
      IssueKey key
      title, state, labels
      assignees, updated_at
      link counts
    }
    class WorkflowLabel {
      internal_id, name
      category, color
      failure, attention
    }
    class IgnoreLabel {
      name, color
      description, epic
    }
    class IssueRef {
      repo_full_name
      number, state
    }
    class PullRequest {
      number, head_sha
      PrHealth
    }
    class Build {
      job_path, number
      status, step
      log_label
    }
    class Session {
      folder
      verdict, decision
      git_status
    }
    class Group {
      GroupKey key
      kind, progress
    }
    class Row {
      RowView
    }
    class Snapshot {
      rows, groups
      footer, taken_at
    }
    Repo "1" --> "0..*" Issue
    Issue "0..*" --> "0..1" WorkflowLabel : status
    Issue "0..*" --> "0..*" IgnoreLabel : hold
    Issue "1" --> "0..*" IssueRef : blocked_by
    Issue "1" --> "0..*" IssueRef : sub_issues
    Issue "0..*" --> "0..1" IssueRef : parent
    Issue "1" --> "0..1" PullRequest
    Issue "1" --> "0..*" Build
    Issue "1" --> "0..1" Session
    Row "1" --> "1" Issue
    Group "1" --> "1..*" Row
    Snapshot "1" --> "0..*" Group
    Snapshot "1" --> "0..*" Row
```

| Relationship | Cardinality | Holds by | When violated |
|---|---|---|---|
| Repo → Issue | 1 – 0..n | one cache file per repo | — |
| Issue → status label | 0..1 | convention: one `status-*` label | 2+ labels or an unknown `status-*` name → `status = None`, anomaly, dark red (planned: F3) |
| Issue → ignore labels | 0..n | `labels.json` `ignore_labels`, case-insensitive (verified) | — |
| Issue → parent | 0..1 | GitHub (one parent per sub-issue) | — |
| Issue → sub-issues | 0..n, cross-repo | GitHub | refs into unconfigured repos stay refs (tooltip only) |
| Issue → blocked-by | 0..n, cross-repo | GitHub | — |
| Issue → blocking | 0..n | **derived** by inverting all shown repos' `blocked_by` (D-17) | undercounts blocked issues in unshown repos: cross-check with `blocking_total` |
| Issue → PR | 0..1 open | branch lookup → open PR with head `<owner>:<branch>` (verified `_find_pr`) | ambiguous branch → no PR (verified `lookup_branch`); closed / merged PR not visible (G-7) |
| Issue → builds | 0..n | display name `<repo> - #<n> - <step> - #<build>` (verified `GROUP_NAME`) | unnamed builds map to no issue (G-1) |
| Issue → session | 0..1 | vscodeclaude launch | store can hold 2+: `get_session_for_issue` logs an error, returns `None` (verified) → anomaly row |
| Group → rows | 1 – 1..n | connected components of parent and blocked-by edges (F5) | — |
| Row → issue | 1 – 1 | a row is an issue plus its derived view | — |
| Snapshot | 1 per publish | engine | — |

## 3. Layers

| # | Layer | Contents | Module (architecture §2–3) | Rules |
|---|---|---|---|---|
| 0 | Stores | GitHub, Jenkins, files on disk | external, mcp-workspace caches, `jenkins_operations`, `workflows/vscodeclaude` | Written by humans, bots, skills, hub actions. The hub reads them only through sources and writes them only through actions / cycles. |
| 1 | Raw facts | `Fact[T](value, fetched_at, error)` per source per issue; `HubSnapshot.issues` (every cached issue of the shown repos) | `hub/core/sources/*` (`FactSource`, H1) | Read-only. Typed per source (§4). No interpretation beyond parsing. |
| 1b | Reference data | repo registry, label catalogue (`labels.json`), hub settings | `hub/core/repos.py`, `config/label_config.py`, `hub/core/settings.py` (H1) | Loaded at start / on change; passed in `AssessContext`. |
| 2a | Cross-row derived facts | link index (inverted blocked-by, parents from sub-issue lists), group membership, next-in-epic set | `hub/core/links.py` (proposal), `hub/core/groups.py` (F5) | Pure functions of layer 1 for the whole snapshot, computed **before** `assess_row` (G-2). |
| 2b | Per-row derived facts | status resolution, holds, PR flags, mismatch, attention, next action, priority, tasks | `hub/core/assess/*` contributors (H1, F2, F3, F5, F13, T1) | Pure; one contributor per concern; attention = max; reasons append. |
| 3 | View | `RowView`, `GroupNode`, column cell text / colour / tooltip / sort key, footer items | `hub/core/model.py`, `hub/core/columns/`, `hub/core/footer/` (H1) | Pure functions of layer 2; no I/O; front-end agnostic (N-03). |
| 4 | UI | Qt roles, tint, greying, inline button | `hub/ui` | Renders the snapshot; never computes a decision. |

**Typed fact parts** (proposal; replaces `RowFacts.parts: Mapping[str, Fact[Any]]`, `RowView.cells: Mapping[str, Any]` and `SourceResult.global_facts: dict[str, Any]` in H1 — G-4):

```python
@dataclass(frozen=True)
class RowFacts:
    key: IssueKey
    repo: RepoRef
    issue: Fact[IssueData]                 # issue_cache (H1)
    session: Fact[SessionPart] | None      # sessions (H1); None = no tracked session
    launch: Fact[LaunchPreview] | None     # issue_cache launch preview (H1)
    jenkins: Fact[JenkinsPart] | None      # jenkins (F2)
    pr: Fact[PrPart] | None                # pr_health (F3); None = no PR-range label
    launch_outcome: Fact[LaunchOutcome] | None  # launch_outcomes (F1)
```

A feature that adds a source adds one field here and one dataclass; mypy then checks every reader. Registries stay as in H1; only the payload types become explicit.

## 4. Field catalogue

### 4.1 Repo

| Field | Type | Source | Cached | Freshness / trigger | Written by | Derivation | Shown as | Actions | Req |
|---|---|---|---|---|---|---|---|---|---|
| `name` | `str` | config.toml section name (verified `coordinator.repos.*`) | memory | hub start (no reload, G-15) | human | — | Repo column | — | R-10 |
| `full_name` | `str` | derived | memory | hub start | — | `RepoIdentifier.from_repo_url(repo_url).full_name` (verified) | Repo tooltip | — | key |
| `repo_url` | `str` | config.toml, required (verified) | memory | hub start | human | — | repo dialog | open repo (planned: F12) | R-101 |
| `executor_job_path` | `str` | config.toml, required (verified) | memory | hub start | human | — | not shown | — | R-32, R-74 |
| `order` | `int` | derived | memory | hub start | — | section order in config.toml | not shown | — | R-23 ties (F5) |
| `auto_merge` | `bool \| None`; `None` = unset = off | config.toml (verified) | memory | hub start | human | — | repo dialog read-only (planned: F1); PR "auto-merge pending" | — | R-64, R-41 |
| `update_issue_labels`, `post_issue_comments` | `bool \| None` | config.toml (verified) | memory | hub start | human | — | not shown | merge honours them (planned: F9) | R-42 |
| `show`, `interactive`, `bot` | `bool`; default on / off / off | hub.json `repos.<name>` (planned: H1; entries F1, F4) | hub.json | on change | hub (dialog) | — | repo dialog checkboxes | toggle | R-60 |
| `chore_label` | `str`, default `chores` | hub.json, F12's key (planned: F12) | hub.json | on change | hub (dialog) | — | repo dialog "Chores (N)" | open chores list | R-102 |
| `last_fetched` | `datetime \| None`; `None` = never | issue cache `last_checked` via `get_issue_cache_last_checked` (verified) | issue cache | every issue poll by any process (hub, CLI, Jenkins jobs) | whoever polled | — | footer / status bar per repo | Refresh | R-16 |
| `last_full_refresh` | `datetime \| None` | issue cache key `last_full_refresh` (verified `CacheData`); no public getter | issue cache | full refresh (`cache_refresh_minutes`, default 1440, verified) | whoever polled | — | footer tooltip | Full refresh | R-73 |
| `fetch_error` | `str \| None` | last poll exception (planned: H1 `RepoState.error`) | memory | each poll | — | — | greyed rows, footer | — | N-01 |
| `paused` | `bool` | derived | — | on toggle | — | `not show` | rows absent, no polling | — | R-60 |

### 4.2 Issue core (`IssueData`)

Source for all raw fields: `GH issue` (list payload; `get_issue` for single reads), cached in the issue cache, refreshed by the incremental poll (default 3 min, H1, D-08), the full refresh (`cache_refresh_minutes`) and the quick refresh (`refresh_issue_in_cache`, planned: MW1). Written on GitHub by humans, skills, bots and hub actions.

| Field | Type | Source | Cached | Freshness / trigger | Written by | Derivation | Shown as | Actions | Req |
|---|---|---|---|---|---|---|---|---|---|
| `key` | `IssueKey` | derived | — | — | — | `(repo.full_name, number)` | Issue column `#518` | double-click → `open_issue` (planned: F7) | R-51 |
| `number` | `int` | GH issue (verified) | issue cache | poll | GitHub | — | Issue column | — | R-10 |
| `title` | `str` | GH issue (verified) | issue cache | poll | human | — | Title column | — | R-10 |
| `body` | `str`, `""` when empty (verified) | GH issue | issue cache | poll | human, skills | — | not shown | — | R-110 input |
| `state` | `str`: `"open"` \| `"closed"` (verified) | GH issue | issue cache | poll; closed issues stay only if passed as `additional_issues` (session issues, verified) | human, merge | — | closed rows only with a session (R-01) | — | R-01 |
| `labels` | `list[str]`, names only, issue order (verified) | GH issue | issue cache | poll; hub writes patch it at once (§5.2) | human, skill, bot, hub | — | via status / holds | — | R-11, R-20 |
| `assignees` | `list[str]` logins (verified) | GH issue | issue cache | poll | human | — | Next Action tooltip | — | R-01, R-03 |
| `user`, `author_association` | `str \| None` (verified) | GH issue | issue cache | poll | GitHub | — | not shown | — | body trust input |
| `created_at`, `updated_at` | ISO `str \| None` (verified) | GH issue | issue cache | poll. `updated_at` moves on edits and label changes on GitHub; not on link changes (mcp-workspace #431) and not on local cache label writes (verified `cache_labels.py`) | GitHub | — | not shown | — | R-23 ties; PR slot fingerprints |
| `url` | `str` (`html_url`, verified) | GH issue | issue cache | poll | GitHub | — | — | `open_issue` | R-50 |
| `locked` | `bool` (verified) | GH issue | issue cache | poll | human | — | not shown | — | — |
| `base_branch`, `base_branch_error` | `NotRequired[str \| None]` (verified) | body `### Base Branch`, only on `get_issue` paths (`issue_to_data` doesn't set them, verified) | issue cache | single reads | human | — | not shown | — | merge base (F9) |
| `cached_at` | ISO `str` per issue, sidecar `cached_at[<n>]`, not on `IssueData` (verified) | issue cache metadata | issue cache | stamped when the entry is re-read | whoever polled | — | (proposal) Status cell tooltip age | — | N-01, G-13 |
| `is_mine` | `bool` | derived | memory | each assess | — | `me in assignees`; `me = get_authenticated_username()` (verified alias `vscodeclaude.config.get_github_username`) | not shown | — | R-01 |
| `assignment` | `Literal["me", "other", "none"]` | derived | — | each assess | — | from `assignees`, `me` | Show unassigned filter | — | R-03, G-5 |
| `tasks` | `TaskCount(open, total) \| None`; `None` = no checkbox | derived | — | with `body` | — | `count_tasks(body)` (planned: T1) | Tasks column, hidden by default | — | R-110 |
| `has_branch` | `bool \| None`; `None` = lookup failed or not needed | `branch cache` via `build_eligible_issues_with_branch_check` (verified) | branch cache | issue poll, launchable rows only (H1) | — | — | Next Action "Needs branch" | — | R-15 |
| `body_trusted` | `bool \| None` | `find_untrusted_launch_keys` (verified; a failed lookup counts as untrusted) | memory | issue poll, "Create and start" rows only | — | — | Next Action "untrusted: review-only" | — | R-15 |

Not available in `IssueData` (verified): `closed_at`, `state_reason` (completed / not planned), milestone, issue type, label colours.

### 4.3 Status label

**Label spec** (`labels.json` `workflow_labels[]`, one bundled file for all repos, `get_labels_config_path()`, verified). Loaded once per process; changes ship with a release; written by nobody at runtime.

| Field | Type | Source | Shown as | Used by | Req |
|---|---|---|---|---|---|
| `internal_id` | `str` (verified) | labels.json | not shown | code rules by id (F3, F13, D-09) | — |
| `name` | `str` `status-NN[suffix]:slug` (verified) | labels.json | Status column `01: created` | — | R-11 |
| `color` | `str`, GitHub hex without `#` (verified) | labels.json | Status cell background | never decides attention (D-22) | R-11 |
| `description` | `str` ≤ 100 chars (verified) | labels.json | Status tooltip | — | R-11 |
| `category` | `Literal["human_action", "bot_pickup", "bot_busy"]` (verified) | labels.json | via `kind` | Show bot / human, mismatch (F2) | R-02 |
| `failure` | `bool`, default `False` (verified) | labels.json | — | priority rank 2 (F5) | R-23 |
| `promotable`, `default` | `bool` (verified) | labels.json | not shown | `/approve`, D-09 | — |
| `bots_follow_up` | `bool` (verified, only `pr_created`) | labels.json | not shown | Jenkins watch keeps watching | — |
| `stale_timeout_minutes` | `int \| None` (verified, `bot_busy` only) | labels.json | not shown | `define-labels` staleness (verified); candidate for M1 grace (C-3) | R-47 |
| `vscodeclaude.commands` | `list[str]` (verified) | labels.json | Next Action tooltip | session-eligible = non-empty (verified `is_status_eligible_for_session`) | R-23 rank 1 |
| `vscodeclaude.requires_branch` | `bool` (verified) | labels.json | — | "Needs branch" | — |
| `vscodeclaude.{emoji, display_name, stage_short, color}` | `str` (verified) | labels.json | not shown (window titles only) | `color` is not attention (D-22) | — |
| `attention` | `Literal["yellow", "red", "dark_red"] \| None` | labels.json (planned: F3) | row tint | attention contributor | R-45..R-47 |

**Per-issue resolution** (all derived, in the `status` contributor, H1; recomputed every assess):

| Field | Type | Derivation | Shown as | Actions | Req |
|---|---|---|---|---|---|
| `status_labels` | `tuple[str, ...]` | `[n for n in labels if n.startswith("status-")]` (verified rule `watch_labels.status_labels`; `get_issue_status` returns the first only) | Status tooltip when 2+ | — | R-47 |
| `status` | `WorkflowLabel \| None`; `None` = no status label or anomaly | the one entry of `status_labels` found in labels.json | Status column | double-click → `refresh_issue` (planned: F7) | R-11, R-51 |
| `status_anomaly` | `Literal["multiple", "unknown"] \| None` | 2+ status labels / name not in labels.json (planned: F3) | Status cell text, dark red | — | R-47 |
| `short` | `str` (`"01"`, `"03f-timeout"`) | `name.split(":")[0].removeprefix("status-")` | Status column prefix | — | R-11 |
| `kind` | `Literal["bot", "human"] \| None` | `bot_pickup`/`bot_busy` → bot, `human_action` → human (H1) | Show bot / human filter | — | R-02 |
| `dispatch` | `WorkflowConfig \| None` | `WORKFLOW_MAPPING[name]` (verified; moves to `workflows/coordinator`, G1): `workflow` = Jenkins step, `next_label` = busy label | not shown | — | R-31 (F2 rules) |
| `pr_range` | `bool` | `internal_id` in F3's list (planned: F3) | — | selects the PR source | R-40 |
| `parked` | `bool` | `internal_id` = awaiting blocker (planned: S1, F13) | Next Action "waiting on #N" | — | R-106 |
| `first_seen_at` | `datetime \| None`; `None` = seen before hub start | first snapshot that showed this label | memory | — | M2 grace (F2), G-6 |

### 4.4 Holds

| Field | Type | Source | Cached | Freshness | Written by | Derivation | Shown as | Actions | Req |
|---|---|---|---|---|---|---|---|---|---|
| ignore-label spec `name`, `color`, `description` | `str` (verified) | labels.json `ignore_labels[]` | — | release | — | — | Next Action tooltip per reason | — | R-21 |
| ignore-label spec `epic` | `bool` (planned: G4) | labels.json | — | release | — | — | group header (F5) | — | R-90 |
| `ignore_matches` | `tuple[str, ...]`, as written on the issue | derived | — | each assess | — | `ignore_reasons(labels, False, names)` (verified) | tooltip | — | R-20 |
| `has_open_blocker` | `bool` | derived | — | with `blocked_by_open` | — | `(blocked_by_open or 0) > 0` (verified `has_open_blocker`); `None` counts as not blocked | held marker | — | R-20 |
| `hold_reasons` | `tuple[HoldReason, ...]`; `HoldReason = LabelHold(spec) \| BlockerHold(ref: IssueRef \| None)` | derived (planned: F5 `hold.py`) | — | each assess | — | one per ignore label (except the `epic` label of a group header); one per open blocker ref, or one count-only "blocked by N" while refs are unknown | tooltip lines | — | R-21 |
| `held` | `bool` | derived (planned: F5) | — | each assess | — | `bool(hold_reasons)` | held marker; no next action | — | R-20, R-21 |

Rule: **the hold decision uses the count** (`blocked_by_open`), as the coordinator and vscodeclaude do (verified); refs only explain it. Hub and bots then agree even while refs lag.

### 4.5 Links

| Field | Type | Source | Cached | Freshness / trigger | Written by | Derivation | Shown as | Actions | Req |
|---|---|---|---|---|---|---|---|---|---|
| `blocked_by_open`, `blocked_by_total`, `blocking_total` | `NotRequired[int \| None]`; `None` = summary missing (verified) | GH issue `issue_dependencies_summary` | issue cache | poll; issues with an open blocker plus `is:blocked` hits re-read on every incremental refresh (verified `cache_dependencies.py`) | human on GitHub | — | held tooltip | — | R-20..R-23 |
| `blocked_by` | `list[IssueRefData] \| None`; `None` = not fetched, `[]` = fetched, none readable | GH issue (planned: MW1) | issue cache | re-listed when counts differ (MW1) | human | — | tooltip "blocked by #N (repo)" | — | R-21, R-22 |
| `sub_issues_total`, `sub_issues_completed` | `int \| None` | GH issue `sub_issues_summary` (planned: MW1) | issue cache | poll (MW1 live test decides re-check) | human | — | epic progress | — | R-13 |
| `sub_issues` | `list[IssueRefData] \| None` | GH sub-issue listing (planned: MW1) | issue cache | parents with `sub_issues_total > 0` | human | — | group members | — | R-12 |
| `parent` | `IssueRefData \| None` | GH issue `parent_issue_url`, if in the list payload (planned: MW1, conditional) | issue cache | poll | human | else derived from `sub_issues` | group | — | R-12 |
| `IssueRefData` | `{repo_full_name: str, number: int, state: str}` | (planned: MW1) | issue cache | as of the referencing issue's listing | — | — | — | — | — |
| `blocking` | `tuple[IssueKey, ...]` | derived | memory | per snapshot | — | invert `blocked_by` across all shown repos' caches (D-17; `LinkIndex`, G-2) | tooltip "blocks #M, #K" | — | R-21, R-23 |
| `blocking_unknown` | `int` | derived | — | per snapshot | — | `blocking_total − len(blocking)` (blocked issues in unshown repos) | tooltip "+N elsewhere" | — | R-21 |
| `ref_state` | `str` | derived | — | per snapshot | — | the referenced issue's own cached `state` when it is cached, else the ref's `state` | tooltip | — | R-22 |

### 4.6 Pull request (`PrPart`)

Source: G3's `assess_pr(...) -> PrHealth` over `BranchLookupCache` + `PullRequestCache` (verified), for open issues with a PR-range label, held ones included (planned: F3). Runs after each issue poll; final slot results kept up to 6 h (`MAX_AGE`, verified) and keyed by fingerprint; non-final ones never stored (verified), re-assessed at most every 2 min (planned: F3); open-PR list re-fetched once older than 60 s (`DUPLICATE_PROTECTION_SECONDS = 60`, verified). Written by nobody in the hub (G3: read-only).

| Field | Type | Source | Cached | Freshness / trigger | Written by | Derivation | Shown as | Actions | Req |
|---|---|---|---|---|---|---|---|---|---|
| `branch` | `str \| None`; `None` = not found / ambiguous / lookup failed (verified `lookup_branch`) | GH GraphQL linked branches | branch cache | issue poll | bot (create-plan) | — | PR tooltip | — | R-41 |
| `pr` | `OpenPullRequest \| None`; `None` = no open PR **or** lookup failed (verified, G-9) | GH PR open list | PR slots `snapshot.prs` | > 60 s | bot (create-pr), human | head label `<owner>:<branch>` | — | — | R-40 |
| `pr.number` | `int` (verified) | GH PR | PR slots | > 60 s | — | — | PR column `#518` | double-click → `open_pr` (planned: F3) | R-40 |
| `pr.head_sha`, `head_branch`, `base_branch`, `updated_at`, `user`, `author_association`, `draft` | per `OpenPullRequest` (verified) | GH PR | PR slots | > 60 s | GitHub | — | tooltip (head SHA) | merge guard (F9) | R-42 |
| `pr_url` | `str` | derived | — | — | — | `https://<host>/<full_name>/pull/<n>`; not in `OpenPullRequest` (verified, G-8) | — | `open_pr` | R-40 |
| `mergeable_state` | `str \| None`; `None` / `"unknown"` = not final (verified) | GH PR | PR slot `mergeable_state` (fp: issue `updated_at`, head SHA, base tip) | final ≤ 6 h; else 2 min | GitHub | — | tooltip | — | R-41 |
| `conflict` | `bool \| None` | derived | — | with slot | — | `mergeable_state == "dirty"` (verified rule) | flag "merge conflict" | — | R-41, R-45 |
| `ci` | `CIStatusData`; `run == {}` = no runs (verified) | GH Actions runs on head SHA | PR slot `ci` (fp: issue `updated_at`, head SHA), stored only when every run completed (verified) | final ≤ 6 h; else 2 min | GitHub | — | tooltip | — | R-41 |
| `ci_state` | `Literal["none", "running", "success", "failure"]` | derived | — | with slot | — | `{}` → none; not completed → running; completed + conclusion | flag "CI failing" / "CI running" | — | R-41, R-45 |
| `alerts` | `AlertsResult{alerts, skipped: int \| None, final}` (verified) | GH code scanning | PR slot `alerts`, stored once CI on head is final (verified) | as `ci` | GitHub | — | flag "code-scanning alerts" (final, non-empty, trusted author only) | — | R-41 |
| `feedback` | `PRFeedback{unresolved_threads, resolved_thread_count, changes_requested, conversation_comments, …}` (verified) | GH GraphQL + REST | PR slot `feedback` (fp: issue `updated_at`, PR `updated_at`) | final ≤ 6 h | human reviewers | — | flag "review feedback" | — | R-41 |
| `author_trusted` | `bool` | derived (planned: G3) | — | with `pr` | — | `is_trusted_author(user, association, trusted)` (verified) | dark red when false | — | R-47 |
| `trusted_feedback` | `bool` | derived (planned: G3) | — | with slots | — | threads, or changes-requested / comments after the 91 → 10 watermark (verified `_check_review_comments`) | flag | — | R-41, R-46 |
| `untrusted_feedback` | `tuple[str, ...]` logins | derived (planned: G3; today a WARNING line, verified) | — | with slots | — | — | flag, dark red | — | R-47 |
| `approved` | `bool \| None`; `None` = unknown until MW3 W-6 lands | GH GraphQL `latestOpinionatedReviews` (planned: MW3 W-6, G3) | PR slot `feedback` | with feedback | human reviewer | latest state per reviewer APPROVED, none CHANGES_REQUESTED | state "approved" | — | R-41 |
| `checks_failed` | `tuple[str, ...]` | derived (planned: G3) | memory | per assess | — | checks that raised a non-rate-limit error | greyed PR cell, tooltip | — | N-01 |
| `escalation_target` | `str \| None` (`internal_id`) | derived (planned: G3 `escalation_target`) | — | per assess | — | merge conflict → failing CI → alerts → feedback | yellow / red code rules (F3) | — | R-45, R-46 |
| `auto_merge_pending` | `bool` | derived (planned: F3) | — | per assess | — | `repo.auto_merge` and `ci_state` in running / success | state | — | R-41 |
| `merge_failed`, `merged` | `bool` | derived (planned: F3) | — | per assess | — | status `internal_id` `merge_failed` / `merged` | state | — | R-41 |
| `merge_ready` | `bool` | derived (planned: F9) | — | per assess | — | `ci_state == "success"`, no conflict, alerts final and empty, no trusted feedback, not held | inline Merge button | `merge` (F9) | R-42 |
| `green_sha` | `str \| None` | derived (planned: F9) | memory | per assess | — | `head_sha` when `merge_ready` | not shown | `verified_sha` for merge | R-42 |
| `assessed_at` | `datetime` | engine | memory | per assess | — | — | PR tooltip age | — | N-01 |

### 4.7 Jenkins (`JenkinsPart`, footer)

Source: one tree query per poll for running and recent builds of all repos' executor jobs (planned: G5 `get_builds_overview`; today `get_recent_builds`, verified), every 5–10 s (planned: F2), cost local. Builds are written by Jenkins.

| Field | Type | Source | Cached | Freshness / trigger | Written by | Derivation | Shown as | Actions | Req |
|---|---|---|---|---|---|---|---|---|---|
| `BuildInfo.job_path`, `folder`, `job_name`, `number`, `url`, `display_name` | `str` / `int` (verified) | Jenkins | memory | 5–10 s | Jenkins | — | Jenkins tooltip | — | R-30 |
| `BuildInfo.status` | `str` in `VALID_STATUSES` = running, success, unstable, failure, aborted, not_built, unknown (verified) | Jenkins `building`, `result` | memory | 5–10 s | Jenkins | — | Jenkins cell `✓` / `✗ failure` | — | R-30 |
| `BuildInfo.timestamp` | `datetime` UTC (verified) | Jenkins | memory | 5–10 s | Jenkins | — | tooltip start | — | R-30 |
| `BuildInfo.duration_ms` | `int \| None`; `None` while running (verified) | Jenkins | memory | 5–10 s | Jenkins | — | tooltip | — | R-30 |
| `repo_name`, `issue`, `step` | `str`, `int`, `str` | derived | — | — | — | `GROUP_NAME` / `BUILD_NAME` on `display_name` (verified, moves to `jenkins_operations`, G5); `step` = `WORKFLOW_MAPPING` `workflow` | — | — | R-30 |
| `waiting` | `bool` | derived | — | — | — | running and `is_unnamed(display_name, number)` (verified) | footer "waiting for an agent" (G-1) | — | R-32 |
| `end` | `datetime \| None` | derived | — | — | — | `timestamp + duration` (verified `build_end`) | tooltip | — | M3 |
| `running_for` | `timedelta` | derived | — | each snapshot | — | `now − timestamp` | Jenkins cell `#412 · 23 min` | double-click → `open_console` (planned: F2) | R-30 |
| `newest` | `BuildInfo \| None` | derived (planned: F2) | memory | 5–10 s | — | newest build of the issue | Jenkins column | `open_console` | R-30 |
| `newest_finished_of_step` | `BuildInfo \| None` | derived (planned: F2) | memory | 5–10 s | — | newest finished build whose step = status `dispatch.workflow` | mismatch rules | — | R-31 |
| `log_label` | `str \| None`; `None` = no label line | log (planned: G5 `log_label`, today `_log_label`, verified) | log cache (finished builds only, planned: G5) | once, when a build turns finished | the workflow writing the label line | `command_section` → `scan_log` → `label_change` → `new_label` (verified) | Jenkins tooltip | — | R-33, R-71 |
| `effective_status` | `list[str] \| None` | derived | — | build finished | — | `current_status(log_label, end, read)` (verified): the cache read wins unless the issue's `updated_at` is older than the build end | Status cell until the quick refresh lands | `refresh_issue` (planned: MW1, F2) | R-71 |
| `mismatch` | `Mismatch(rule: "M1" \| "M2" \| "M3", reason: str) \| None` | derived (planned: F2, D-05) | — | each assess | — | rules M1–M3 | dark red, why line | — | R-31, R-47 |
| `executors_busy`, `executors_total`, `queue_length` | `int` | Jenkins `/computer`, `/queue` (planned: G5 `get_executor_summary`; `QueueSummary` exists unused, verified) | memory | with builds poll | Jenkins | — | footer | — | R-32 |
| `jenkins_error_since` | `datetime \| None` | engine | memory | each poll | — | — | footer "Jenkins unreachable since" | — | N-01 |
| `cpu_percent` | `float` | `psutil.cpu_percent(interval=None)` (planned: F2) | memory | 2–5 s | — | — | footer | — | R-32 |

### 4.8 Session (`SessionPart`)

Source: `load_sessions()` + `build_assessments(sessions, cached_issues_by_repo, fetch_missing=False)` (verified; `fetch_missing` planned: G2), every 10 s, local (planned: H1). The sessions file is written by vscodeclaude launch / cleanup / `apply_assessments` (CLI and F1's cycle); the hub's source never calls `apply_assessments`.

| Field | Type | Source | Cached | Freshness / trigger | Written by | Derivation | Shown as | Actions | Req |
|---|---|---|---|---|---|---|---|---|---|
| `folder` | `str` path (verified) | sessions file | sessions file | 10 s | vscodeclaude | — | Next Action tooltip "Folder" | `open_session`, `delete_session_folder` (planned: F1) | D-03, R-65 |
| `repo`, `issue_number` | `str` owner/repo, `int` (verified) | sessions file | sessions file | 10 s | vscodeclaude | — | — | — | key |
| `status` (label at launch / last update) | `str` (verified) | sessions file | sessions file | 10 s | vscodeclaude (`update_session_status`) | — | tooltip "launched at 07" | — | R-15 |
| `vscode_pid`, `vscode_pid_create_time` | `int \| None`, `float \| None` (verified) | sessions file | sessions file | 10 s | vscodeclaude | — | not shown | — | — |
| `started_at`, `restarted_at` | ISO `str`, `NotRequired[str]` (verified) | sessions file | sessions file | 10 s | vscodeclaude | — | tooltip | — | R-15 |
| `is_intervention` | `bool` (verified) | sessions file | sessions file | 10 s | vscodeclaude | — | tooltip | — | — |
| `last_active`, `last_active_rule` | `bool \| None`, `str \| None`; `None` = never observed (verified) | sessions file | sessions file | `apply_assessments` only | vscodeclaude | — | not shown | — | confirmation guard |
| `signals` | `DetectionSignals` (folder_exists, title_match, cmdline_match, pid_alive, found_pid, age_seconds, within_grace, directory_empty, window_count, title_authoritative; verified) | OS, file system | memory | 10 s | — | `gather_signals` | tooltip "VS Code" | — | D-03 |
| `verdict` | `LivenessVerdict(active, rule)` (verified) | derived | memory | 10 s | — | `assess_liveness` (verified) | tooltip "VS Code: open (title)" | — | R-15 |
| `issue_state` | `IssueState` (is_open, is_stale, is_blocked = ignore label, is_unassigned, is_eligible, stale_target, blocked_label, dependency_blocked; verified) | derived from issue cache | memory | 10 s | — | `_issue_facts` → `assess_issue_state` (verified) | why lines | — | R-15 |
| `decision` | `Decision(action: SessionAction, reason, destructive)`; actions keep_active, restart, delete, remove_missing, investigate_zombie, skip, hold (verified) | derived | memory | 10 s | — | `decide` (verified) | Next Action (hub wording table, H1) | inline action | R-15 |
| `git_status` | `str`: Clean, Dirty, Missing, No Git, Error (verified) | git | memory | 10 s | — | `get_folder_git_status` | tooltip "Git"; delete confirm text | `delete_session_folder` | D-03, R-65 |
| `to_be_deleted` | `bool` | `.to_be_deleted` registry in `workspace_base` (verified `load_to_be_deleted`) | file | 10 s | vscodeclaude | — | tooltip | — | R-65 |
| `launch_preview` | `LaunchPreview(eligible, needs_branch, untrusted)` | derived from `build_eligible_issues_with_branch_check`, `find_untrusted_launch_keys` (verified) | memory | issue poll | — | — | Next Action for no-session rows | — | R-15 |
| `launch_outcome` | `LaunchOutcome(repo, issue, started \| restarted \| deleted \| skipped, reason, at)` (planned: G2, F1) | cycle result | memory | each launch cycle | hub cycle | — | why line "skipped: <reason>" | — | R-83 |

### 4.9 Work group

All derived per snapshot by the grouper (planned: F5) from the link index over `HubSnapshot.issues`; memory only.

| Field | Type | Derivation | Shown as | Req |
|---|---|---|---|---|
| `key` | `GroupKey` | header issue | — | R-12 |
| `kind` | `Literal["epic", "chain", "single"]` | epic: header has an `epic` label or `sub_issues_total > 0`, but an epic-flagged issue with `sub_issues_total == 0` is `single` (D-20); chain: blocked-by component without epic | group row | R-12, R-90 |
| `header` | `IssueKey` | epic, else chain head (blocks others, not blocked); several epics → highest priority | first row | R-12 |
| `members` | `tuple[IssueKey, ...]` | connected component (union-find on parent and blocked-by edges, cross-repo) | children | R-12 |
| `external_refs` | `tuple[IssueRefData, ...]` | refs into unconfigured or unshown repos | header tooltip | R-21 |
| `progress` | `tuple[int, int] \| None` | `(sub_issues_completed, sub_issues_total)` of an epic header; `None` unless total > 0 | "3 of 10 done" | R-13 |
| `next_in_epic` | `frozenset[IssueKey]` | open sub-issues without open blockers and not started (status 01 or none) | highlight | R-22 |
| `rank` | `int` | best member's priority rank (F5 table) | default order | R-23, D-12 |

### 4.10 Row view (`RowView`)

Built by `assess_row()` (H1) from `RowFacts` + `AssessContext` (+ link index, G-2); filter stage and grouper run after it. Memory only; recomputed on every snapshot.

| Field | Type | Derivation | Shown as | Actions | Req |
|---|---|---|---|---|---|
| `key`, `repo_name`, `title`, `url` | as §4.1–4.2 (H1) | copied | Issue, Repo, Title columns | `open_issue` | R-10 |
| `status` | `StatusInfo \| None` (H1) | §4.3 | Status column | `refresh_issue` | R-11 |
| `kind` | H1: `Literal["bot", "human", "unassigned", "none"]`; proposal: `category` + `assignment` (G-5) | §4.3, §4.2 | filters | — | R-02, R-03 |
| `attention` | `Attention` NONE / YELLOW / RED / DARK_RED (H1) | max over contributors: label `attention` (F3), PR code rules (F3), anomalies (F3), mismatch (F2) | row tint | — | R-45..R-47 |
| `attention_reasons` | `tuple[str, ...]` | one line per level emitted | Next Action header legend / tooltip | — | R-15 |
| `held`, `hold_reasons` | §4.4 | — | marker, tooltip | — | R-20, R-21 |
| `next_action` | `str` | session `decision` → hub wording; no session → launch preview; bot rows "bot: waiting" / "bot: running"; held, context and filtered rows → none; parked → "waiting on #N" (F13) | Next Action column | — | R-15 |
| `why` | `tuple[str, ...]` | `SessionAssessment.to_explain()` lines + Folder / Git / VS Code (H1) + hold, PR, mismatch, launch-outcome lines | Next Action tooltip | — | R-15 |
| `inline_action` | `str \| None` action id | applicable `inline` action with the lowest `order` (H1) | button in Next Action cell | run action | §4 principles |
| `cells` | H1: `Mapping[str, Any]`; proposal: typed parts (G-4) | per contributor (Jenkins, PR, tasks, pinned) | Jenkins, PR, Tasks columns | double-click per column | R-30, R-40, R-110 |
| `priority` | `tuple` sort key | rank (F5 table), then oldest `updated_at`, repo order, number | default sort | header click overrides | R-23 |
| `stale` | `frozenset[str]` source names (H1) | `Fact.error` set, or age > 3 × the source interval (proposal) | greyed cells | — | N-01 |
| `context` | `bool` (H1) | selected only by context selectors (F5 epic headers, sleeping next-in-epic; F11 favourites) | greyed, no next action | — | R-13, R-22, R-100 |
| `highlight` | `bool` (H1) | `key in next_in_epic` (F5) | emphasised | — | R-22 |
| `filtered` | `bool` (H1) | Show bot / human / unassigned and F8 column filters | grouper decides (D-04) | — | R-02..R-04, R-108 |
| `pinned` | `bool` (F11, today `cells["pinned"]`) | favourite label | Favourites group | — | R-100 |
| `busy` | `str \| None` (proposal) | pending action on this row (refresh, merge) | "refreshing…", "merging…" | repeat clicks ignored (F7) | R-71, R-42 |
| `anomalies` | `tuple[str, ...]` (proposal) | 2+ status labels, unknown label, 2+ sessions, unmapped build | dark red why lines | — | R-47 |

### 4.11 Snapshot and footer

| Field | Type | Source | Cached | Freshness | Shown as | Req |
|---|---|---|---|---|---|---|
| `issues` | `Mapping[IssueKey, IssueData]` (H1) | issue cache, all shown repos | issue cache | issue poll | context for links, groups, selectors | R-12 |
| `rows` | `tuple[RowView, ...]` (H1) | engine | memory | each publish | table | R-10 |
| `groups` | `tuple[GroupNode, ...]` (missing in H1, G-3) | grouper | memory | each publish | tree | R-12 |
| `repos` | `Mapping[RepoName, RepoState(last_fetched, error, paused)]` (H1) | issue cache, engine | memory | issue poll | footer / status bar | R-16 |
| `sources` | `Mapping[str, SourceState(last_ok, last_error, next_due, running)]` (H1) | engine | memory | each poll | footer `engine_state` | N-01 |
| `rate_limit` | `Mapping[str, RateLimitStatus(limit, remaining, used, reset_at, observed_at)]`; `{}` = no call yet | `get_rate_limit_status()` (planned: MW3 W-4, F14) | memory (process-wide) | 15 s, local | footer `3 120/5 000 · resets 14:32` | R-109 |
| `stretch_factor` | `float \| None`; `None` = paused until reset | derived `stretch_factor` (planned: F14) | memory | 15 s | footer tooltip | R-109 |
| `executors`, `queue`, `cpu` | §4.7 | Jenkins, psutil | memory | 2–10 s | footer | R-32 |
| `notifications` | `tuple[Notification(issue, level, reason), ...]` | derived: attention transitions into red / dark red vs. previous snapshot (planned: F11) | memory | each publish | tray message | R-105 |
| `taken_at` | `datetime` (H1) | engine clock | memory | each publish | footer | N-01 |

### 4.12 Hub settings (`hub.json`)

Written only by the hub (`SettingsStore.update`, H1); each feature owns one top-level key; unknown keys survive a save. Settings only (§5.6).

| Key | Type | Owner | Default | Req |
|---|---|---|---|---|
| `repos.<name>` | `{show: bool, interactive: bool, bot: bool}` | H1 (entries F1, F4) | `{true, false, false}` | R-60, D-28 |
| `launch` | `{interactive: bool, bot: bool}` | H1 (toolbar entries F1, F4) | `{false, false}` | R-61 |
| `filters` | `{show_bot, show_human, show_unassigned: bool}` | H1 | — | R-02, R-03 |
| `column_filters` | `{<column id>: list[str]}` excluded values | H1 (UI F8) | `{}` | R-108 |
| `table` | sort column / order, widths, visible columns | H1 | `ColumnSpec.default_visible` | R-14 |
| `window` | geometry | H1 | — | R-14 |
| F11 key | `close_to_tray: bool` (+ favourite label if not in labels.json) | F11 | — | R-105, R-100 |
| F12 key | `chore_label` per repo | F12 | `chores` | R-102 |

## 5. Rules

### 5.1 One writer per field

GitHub is the arbiter for issue facts; there are several writers by nature. The hub keeps the number of hub-side writers to one per store.

| Store / field | Writers | Hub-side writer | Conflict handling |
|---|---|---|---|
| Status label on GitHub | human, skills (`/issue_approve`: 01 → 02 / 01b), Jenkins workflows (busy → next, failure labels), coordinator dispatch (pickup → busy), PR-health escalation (10 → 71 / 81 / 91), F4 gate (02 → 01b), merge (10 → 99 / 99f) | the action or cycle that changes it (F4 cycle, F9 action) | GitHub first, then the cache patch (§5.2); a failed GitHub write never patches the cache. |
| Issue cache files | hub sources, CLI, Jenkins jobs, all through mcp-workspace | the `issue_cache` source (polls), F7 / F2 quick refresh, label patches | MW2 lock + reload-merge-save (W-2). The hub never writes `IssueData` keys itself. |
| PR slots, branch cache | PR source (hub), coordinator `check_pr_health` | `pr_health` source | Newer snapshot wins on save (verified `_merged_snapshot`). |
| Sessions file | vscodeclaude (CLI and F1's cycle), `delete_session_folder` (F1) | F1 cycle and action only | `sessions` source is read-only; no lock today (G-14). |
| Log cache | G5 helper (hub Jenkins source, Jenkins watch) | `jenkins` source | Finished builds only; byte-exact; never rewritten. |
| `hub.json` | hub | `SettingsStore` | Atomic write; one owner per top-level key. |
| `labels.json`, `config.toml` | release / human | none | Read-only for the hub. |

### 5.2 Label writes by hub actions

1. Write on GitHub (`update_workflow_label` / `apply_final_label`, existing code).
2. On success, patch the cache: `update_issue_labels_in_cache(repo_identifier, number, old, new)` (verified signature; swaps one label, never raises, logs a miss). Swap the whole set with `set_issue_labels_in_cache` when more than one label changes.
3. The patch touches only `labels`: not `updated_at`, not `cached_at`, not `last_checked` (verified). PR slot fingerprints stay valid; the next poll replaces the entry anyway.
4. The engine re-reads the cache files (no GitHub call) and publishes a snapshot (R-72). Keep a memory `local_write_at` per issue: a log label from a build that ended before it must not override the write through `current_status` (G-17).

### 5.3 Unknown vs. empty

| Field | Unknown | Empty / no | Rule |
|---|---|---|---|
| `blocked_by_open` | `None` (no summary, v2 entry) | `0` | Hold logic counts `None` as 0 (verified); the tooltip says "dependencies unknown". |
| `blocked_by`, `sub_issues` | `None` (not fetched) | `[]` | Show counts only while `None`. |
| `sub_issues_total` | `None` | `0` | Progress only when > 0 (D-20). |
| `approved` | `None` until MW3 W-6 / with `first_hit_only=True` | `False` | No "approved" flag while `None`. |
| `mergeable_state` | `None` / `"unknown"` | — | No conflict flag; re-assess in 2 min. |
| `ci` | `final == False` with runs | `run == {}` (no runs) | `ci_state` "running" vs. "none". |
| `alerts` | `final == False` | `alerts == []` and `final` | Flag only when final. |
| `pr` | lookup failed (today indistinguishable, G-9) | no open PR | PrHealth must carry the failure. |
| `branch` | lookup failed (today indistinguishable) | not found / ambiguous | Same. |
| Session issue facts | issue missing from cache with `fetch_missing=False` (G-10) | — | Today's all-clear default reads as eligible; must be a third state. |
| `Fact.value` | `None` with `error` set | `None` without error = source found nothing | Greyed cell vs. empty cell. |
| `rate_limit` | `{}` before any call | — | Footer "unknown" (F14). |
| `duration_ms` | `None` while running | — | — |
| `first_seen_at` | `None` = before hub start | — | Grace rules treat `None` as "long ago". |

### 5.4 Timestamps per source

All times are timezone-aware UTC in the core; `IssueData` times are ISO strings parsed with `parse_iso_timestamp`.

| Source | Timestamps available | Staleness shown from |
|---|---|---|
| Issue cache | `last_checked`, `last_full_refresh`, `updates_covered_through` per repo; `cached_at[n]` per issue (verified) | `last_checked` per repo (R-16); per row `cached_at` once readable (G-13) |
| PR source | `snapshot.fetched_at` (open-PR list), slot `expires_at` (verified); `assessed_at` (memory) | `assessed_at` |
| Jenkins | poll time (memory); `BuildInfo.timestamp`, `end` | poll time; error since |
| Log cache | file mtime | — (immutable) |
| Sessions | sessions file `last_updated` (verified); detection snapshot time | poll time |
| Rate limit | `observed_at` per resource (planned: MW3) | age in footer tooltip |
| Every fact | `Fact.fetched_at`, `Fact.error` (H1) | cell grey when `error` or age > 3 × interval |

### 5.5 Never in the issue cache

The cache is shared with the CLI and Jenkins jobs and holds GitHub facts only. Never added to `IssueData` or the cache file: attention, holds, groups, inverted `blocking`, PR health, builds, log labels, session state, task counts, mismatches, `first_seen_at`, priorities, filter state. No hub-specific keys, no "hub" section in the file.

### 5.6 `hub.json` holds settings, never facts

No fetched data, no derived data, no timestamps of polls, no notification state, no PR head SHAs, no session state. A deleted `hub.json` loses preferences only. Label **definitions** (favourite, epic, attention) belong in `labels.json`; per-user **choices** (which chore label, which columns) in `hub.json`.

### 5.7 Memory-only state

Lost on restart, and must be harmless to lose: `first_seen_at` (M2 restarts its grace), previous attention (F11 sends one start-up summary), non-final `PrHealth`, Jenkins change baseline (`changed_builds`), launch outcomes, pending-action markers, last PR number seen before merge (G-7), `local_write_at`.

## 6. Gaps, conflicts, naming clashes

### Gaps (no source yet, or the source is ambiguous)

| ID | Gap | Where it bites | Proposal |
|---|---|---|---|
| G-1 | A build waiting for an agent is unnamed (`#412`), so its issue is unknown: the Executor sets the display name only after it gets an agent (verified `find_waiting_build` docstring). | F2 Scope, column spec "`#412 · waiting` before an agent" per row | Add the build's `LABEL` parameter to the tree query (`actions[parameters[name,value]]`) in G5, or show waiting builds only in the footer. |
| G-2 | Cross-row facts at assess time: hold tooltip "blocks #M" (F5 `hold.py`), priority rank 3 "blocking others" (F5 `priority.py`) and next-in-epic highlight (F5 `epic.py`) need the inverted links and groups, but `assess_row` runs per row before the grouper, and `AssessContext` holds only label config and settings (H1, Row assessment). | F5 | Build a `LinkIndex` (blocking, parents, components, next-in-epic) once per snapshot from `HubSnapshot.issues`, put it in `AssessContext`; the grouper reuses it. |
| G-3 | `HubSnapshot` (H1 Core model) has `rows` but no tree; architecture §3 says the snapshot carries the tree, and a Textual UI must reuse the grouping. | H1, F5 | Add `groups: tuple[GroupNode, ...]` to `HubSnapshot`. |
| G-4 | Untyped payloads: `RowFacts.parts: Mapping[str, Fact[Any]]`, `RowView.cells: Mapping[str, Any]`, `SourceResult.global_facts: dict[str, Any]` (H1); F11 already uses `cells["pinned"]` as a contract between features. This is the "no data model" failure of vscodeclaude again. | H1, F11 | Typed fact parts (§3) and typed cell dataclasses; string keys only as module constants. |
| G-5 | `RowView.kind` mixes category (bot / human) with assignment (unassigned). An unassigned issue at a bot label is both. | H1, R-02 / R-03 | Two fields: `category`, `assignment`; filters combine them. |
| G-6 | No time at which the current status label was set: `IssueData` has `updated_at` only; label events come per issue on demand (W-5) or in the PR slot for status-10 issues only (verified `label_events`). | F2 M2 grace ("first seen"), any "stuck since" display | `first_seen_at` in memory (lost on restart, §5.7); label events only in the history view. |
| G-7 | The PR cache lists open PRs only (`get_pulls(state="open")`, verified): after merge the PR number is gone. F3: "number only if seen earlier". | F3 PR flags "merged", R-41 | Memory of the last PR number per issue; or `query_issue_prs` (mcp-workspace `issue_prs.py`, one GraphQL call, includes closed PRs; not exported by the shim) on demand in the detail view. |
| G-8 | `OpenPullRequest` has no URL. | F3 `open_pr` | Build from host, `full_name`, number. |
| G-9 | "No PR" and "PR lookup failed" both give `(branch, None)` (`_resolve_pr_target`, verified); `lookup_branch` returns `None` for not found, ambiguous and errors. | F3 greying (N-01) | G3's `PrHealth` carries `lookup_error`. |
| G-10 | G2: with `fetch_missing=False` a missing session issue gets "unknown issue facts", but `IssueFacts` has only bools and the no-cache default is all-clear, i.e. eligible (verified `build_assessments`). | G2, H1 `sessions` source | `IssueFacts \| None` (unknown) and a `decide` branch that never restarts or deletes on unknown facts. |
| G-11 | `blocked_by_open = None` (v2 cache entries, missing summary) counts as "not blocked" (verified). | F5 holds | Keep the rule (matches bots), show "dependencies unknown". |
| G-12 | Three repo spellings (section name, `owner/repo`, `cache_safe_name`) and no case normalisation; Jenkins builds carry the section name, refs and sessions the full name. | F2 build → row mapping, F5 cross-repo refs | Repo registry (§1); casefolded keys. |
| G-13 | Per-issue `cached_at` exists in the cache file but has no public getter; `get_issue_cache_last_checked` is per repo. | F2 M3 "cache refreshed after the build end", per-row freshness after quick refresh | Ask mcp-workspace for a getter (or have `refresh_issue_in_cache` return the stamp, MW1). |
| G-14 | Sessions file has no lock; F1's cycle and the CLI `vscodeclaude launch` can both write it; the store can hold two sessions for one issue (verified). | F1 in "both" mode with the `.bat` loop | MW2 `file_lock` around sessions-file writes; anomaly line for duplicates. |
| G-15 | config.toml is read at start; no reload trigger after "Open config". | H1 R-66 | Reload on "Open config" window close or file mtime check per issue poll. |
| G-16 | Epic progress counts every sub-issue, including ones in unshown repos; "completed" is GitHub's `sub_issues_summary` semantics (analytical: closed, any reason). | F5 R-13 | Document; tooltip lists unshown members as refs. |
| G-17 | Cache label patches don't move `updated_at`, so `current_status` can prefer an older log label over a hub write. | F2 build-finished path | `local_write_at` (§5.2). |

### Conflicts with other docs

| # | Conflict | Files |
|---|---|---|
| C-1 | `blocking` list in the cache: MW1 §2 adds `blocked_by, blocking: list[IssueRefData] \| None` and §3 keeps "`is:blocking` search vs. hub-side inversion" open; mcp-workspace-improvements.md W-1 ("No `blocking` list: the hub inverts", strategy 2 "Rejected: an extra `is:blocking` search"), F5 Data ("No `blocking` list (D-17)") and D-17 say the hub inverts. This model treats `blocking` as derived only. | `issues/MW1-…md` §2, §3, Decisions; `mcp-workspace-improvements.md` W-1; `issues/F5-work-groups.md` Data; `open-decisions.md` D-17 |
| C-2 | Parking on ignore labels: S1 Scope ("an open blocker … or an ignore label on the issue → … 01b"; "Held = any `ignore_labels` label or an open native blocked-by link … any hold counts") and F13 ("waiting on #N (or the ignore label's name)") park on ignore labels; D-23, D-13, R-106 and F4 park only on an open native blocker. | `issues/S1-analysed-awaiting-blocker.md` Scope; `issues/F13-awaiting-blocker-in-hub.md` Scope; `open-decisions.md` D-13, D-23; `requirements.md` R-106; `issues/F4-launch-bot.md` Dispatch gate |
| C-3 | Stuck threshold: F2 M1 uses a fixed G = 10 min (`COORDINATOR_IDLE_MINUTES`); `labels.json` already carries `stale_timeout_minutes` per `bot_busy` label (15–120 min, verified). Two "stuck" definitions. | `issues/F2-jenkins.md` Mismatch rules M1; `src/mcp_coder/config/labels.json` |
| C-4 | Snapshot tree: architecture §3 diagram and bullet put the tree in `HubSnapshot`; H1's `HubSnapshot` has no tree field (G-3). | `architecture.md` §3; `issues/H1-hub-skeleton-status-board.md` Core model |
| C-5 | Duplicate-protection window: the `get_all_cached_issues` docstring says "skip if checked < 50 seconds ago" and "Returns empty list if duplicate protection triggers"; the constant is 60 s and the code returns the cached list (verified). The hub docs (60 s) are right. | mcp-workspace `issues/cache.py` docstring |

### Naming clashes

| Word | Meanings today | Proposal |
|---|---|---|
| status | issue's `status-*` label; `VSCodeClaudeSession.status` (label at launch); `BuildInfo.status` (running / success …); `SourceState`, `RepoState` | `status_label`, `launch_label`, `build_status`; keep `*State` for engine bookkeeping |
| blocked / held / hold | label `blocked`; `blocked_by` links; `IssueState.is_blocked` = ignore label only, `dependency_blocked` = native link (verified); `SessionAction.HOLD` = native blocker, kept not restarted (verified); `RowView.held` = either | Hub uses `held` for "any hold reason", `blocked_by` only for links; never `is_blocked` in hub code |
| stale | `RowView.stale` (fact age); `IssueState.is_stale` (label changed since launch); `stale_timeout_minutes` (stuck bot label); stale cache entries | `stale` only for fact age; `label_moved` for the session case |
| epic | label flag `epic: true`; any issue with sub-issues; group kind | `epic_label` (flag), `is_parent` (sub-issues > 0), `GroupKind.EPIC` (both and > 0) |
| repo | `[coordinator.repos.<name>]` name; `owner/repo`; Jenkins `<repo>` (= section name) | `repo_name` vs. `repo_full_name` everywhere, as in §1 |
| color | labels.json hex `color`; `vscodeclaude.color` name; attention tint | `label_color`; attention is a level, not a colour |
| context | `RowView.context`; `PollContext`, `AssessContext`, `CycleContext` | `RowView.context_only` |
| IssueFacts | vscodeclaude `IssueFacts` (assessment input, verified) vs. hub "issue facts" (`Fact[IssueData]`) | hub never names a type `IssueFacts` |
| refresh | full / incremental cache refresh; `refresh_issue_in_cache`; `ActionResult.refresh` (sources to re-poll) | `quick_refresh` for one issue in hub wording |
| ignore labels | `get_ignore_label_names` (configured case), vscodeclaude `get_ignore_labels` (lower-cased set), planned `get_ignore_label_specs` (G4) | G4 already avoids the clash; hub uses the specs only |
