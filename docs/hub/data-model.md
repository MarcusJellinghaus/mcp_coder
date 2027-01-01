# Hub — data model

Status: agreed; work tracked in epic [#1561](https://github.com/MarcusJellinghaus/mcp_coder/issues/1561). Requirements: [requirements.md](requirements.md) (`R-nn`, `N-nn`). Design: [architecture.md](architecture.md). Decisions: [open-decisions.md](open-decisions.md) (`D-nn`). Steps: [implementation-plan.md](implementation-plan.md) (step ID → issue).

This document is the reference for the hub's core types and fields; the architecture and the step issues link here instead of restating them. The hub is a list of issues, plus open PRs that no issue row shows (§4.10). Every fact the hub shows hangs off one issue or PR, under one key, from one source, with one timestamp.

**Markers.** "(verified)" = checked in code on 2026-12-05 (mcp_coder `main` as on branch `docs/hub-design`; mcp-workspace `origin/main`). "(planned: Xn)" = added by step Xn. No marker = proposal of this document.

**Upstream types are opaque payloads.** `IssueData`, `VSCodeClaudeSession`, `SessionAssessment`, `PrHealth`, `BuildInfo` and the `labels.json` entries are used as they are. This document lists only the fields a hub rule, column or action reads, and the fields the hub derives.

## 1. Identity keys

| Key | Type | Value | Notes |
|---|---|---|---|
| `RepoName` | `str` | `[coordinator.repos.<name>]` section name | config.toml, Jenkins `LABEL` / display names (`build_jenkins_label(repo_name, "#n", workflow)`, verified), `hub.json` `repos.<name>`. Renaming a section orphans its `hub.json` toggles and older builds. |
| `RepoFullName` | `str` | `RepoIdentifier.from_repo_url(repo_url).full_name` (verified) | Issue cache files, sessions file `repo`, MW1 refs, `cached_issues_by_repo`. Values are stored in the registry's canonical spelling, never casefolded: `build_assessments` looks up `cached_issues_by_repo.get(session["repo"])` case-sensitively (verified `assessment.py`). Only lookups casefold (`RepoRegistry.by_full_name`). One GitHub host assumed. |
| `IssueKey` | `tuple[RepoFullName, int]` | `(full_name, number)` | Everything per issue. Refs into unconfigured repos keep their raw spelling. |
| `BuildKey` | `tuple[str, int]` | `(job_path, number)` | Jenkins facts, log cache, `changed_builds` (planned: G5). |
| `SessionKey` | `str` | absolute `folder` | Sessions file, `build_assessments` result (verified). |
| `GroupKey` | `IssueKey` | the component's epic when it has exactly one, else its smallest open member key | Stable: changes only when the membership changes, not when priority or the chain head changes. The header is a separate field (§4.9). A group also holds the closed rows `LinkIndex.closed_groups` maps to it; a closed row keeps the key of the group it joins. |
| `LabelId` | `str` | `internal_id` in `labels.json` (verified) | New hub rules match by id (D-09); GitHub sees only `name`. Existing tables stay keyed by name (`WORKFLOW_MAPPING`, `PRIORITY_ORDER`, `PR_CREATED_LABEL`, verified). |

**Repo registry** (`hub/core/repos.py`): one immutable `RepoRef(name, full_name, repo_url, executor_job_path, order, auto_merge, update_issue_labels, post_issue_comments, local_path)` per configured repo (`executor_job_path` optional: `str | None`; `local_path`: `Path | None`, default `None`), built from config.toml at start and rebuilt when the file's mtime changes (G-15); a section that cannot be loaded (e.g. `repo_url` missing, a wrongly typed field) gets no `RepoRef`, only an entry in `RepoRegistry.errors`, shown as its `RepoState.error`; lookups `by_name`, `by_full_name` (casefolded). Every source maps its own spelling through it; nothing else converts between section name, `owner/repo` and `cache_safe_name`. Dispatch settings (`github_credentials_id`, `executor_os`) are not in `RepoRef`: F4 reuses `run_dispatch_cycle`, which loads the repo config itself.

## 2. Entities and relationships

```mermaid
classDiagram
    direction LR
    class Repo { RepoRef; toggles (hub.json) }
    class Issue { IssueKey; IssueData }
    class WorkflowLabel { internal_id, name, category, failure, attention }
    class IgnoreLabel { name, color, description, epic }
    class IssueRef { repo_full_name, number, state }
    class PullRequest { PrHealth }
    class Build { BuildInfo; label; log_label; excerpt }
    class Session { VSCodeClaudeSession; SessionAssessment }
    class Group { GroupKey; header; kind; progress }
    class Row { RowView }
    class Snapshot { rows; groups; footer; taken_at }
    Repo "1" --> "0..*" Issue
    Issue "0..*" --> "0..1" WorkflowLabel : status
    Issue "0..*" --> "0..*" IgnoreLabel : hold
    Issue "1" --> "0..*" IssueRef : blocked_by / sub_issues
    Issue "0..*" --> "0..1" IssueRef : parent
    Issue "1" --> "0..1" PullRequest
    Issue "1" --> "0..*" Build
    Issue "1" --> "0..*" Session
    Row "1" --> "1" Issue
    Group "1" --> "1..*" Row
    Snapshot "1" --> "0..*" Group
```

| Relationship | Cardinality | Holds by | When violated |
|---|---|---|---|
| Repo → Issue | 1 – 0..n | one cache file per repo | — |
| Issue → status label | 0..1 | convention | 2+ `status-*` labels or an unknown name → status `None`, dark red reason (set by H1a's `status` contributor, which owns the rule) |
| Issue → ignore labels | 0..n | `labels.json` `ignore_labels`, case-insensitive (verified) | — |
| Issue → parent / sub-issues / blocked-by | 0..1 / 0..n / 0..n, cross-repo | GitHub, MW1 refs | refs into unconfigured repos stay refs (tooltip only) |
| Issue → blocking | 0..n | **derived** by inverting the `blocked_by` refs of **open** cached issues (D-17, `LinkIndex`) | blocked issues in unshown repos are not counted |
| Issue → PR | 0..1 open | branch lookup → open PR with head `<owner>:<branch>` (verified) | ambiguous branch → no PR; closed / merged PRs are not listed (verified `get_pulls(state="open")`), but the last open PR number is remembered in `RowMemory.last_pr_number` and shown for merged rows |
| Issue → builds | 0..n | build parameter `LABEL` `<repo> - #<n> - <step>` (planned: G5), display name as fallback (`parse_build_name`) | test builds (`<repo> - <branch> - test`) map to no issue |
| Issue → sessions | 0..n, normally 0..1 | vscodeclaude launch | 2+ sessions not in `to_be_deleted` → one row, dark red reason, next action `close the extra sessions` (set by the `next_action` contributor, which owns the rule; verified: `get_session_for_issue` logs an error and returns `None`) |
| Repo → no-issue session | 0..1, in the repo folder (D-19) | F12 (R-104) | repo-level, never a row |
| Group → rows | 1 – 1..n | connected component of the `LinkIndex` (F5), plus the closed rows mapped to it by `LinkIndex.closed_groups` | — |
| Row → issue | 1 – 1, or 0 for a PR row | a row is an issue plus its derived view, or an open PR without an issue row (`RowView.kind`, §4.10) | — |

**Closed issues in the cache.** The incremental refresh lists `state="all"` and merges closed issues in; only the full refresh (`cache_refresh_minutes`, default 1440) clears them (verified `cache.py` `_fetch_and_merge_issues`, step 5). Closed session issues are also kept through `additional_issues`, and so are the hub's kept and active rows (`extra_issues`, §3 "Kept merged rows"). So the cache holds an arbitrary set of closed issues. Rule: a closed cached issue resolves a ref's state and gets a group in `LinkIndex.closed_groups`; it is never a graph node (never in `components`), never an inversion source, never a row unless it has a session (R-01) or the `kept_merged` selector keeps it (§3). Its group is the first rule that matches:

1. Parent open and cached → the parent's work group.
2. Parent closed and cached → the group the parent itself resolves to.
3. A direct blocked-by link to an open cached issue, either direction → that issue's group; on several matches the smallest `IssueKey` wins.
4. Otherwise → its own key (standalone).

"Parent" is the issue's own `parent` field only; an uncached parent skips rules 1 and 2. A closed issue that is itself the `parent` of a cached issue (closed epic) skips rule 3, so it keeps its own key and its closed children join it by rule 2. Closed issues on a `parent` loop skip rules 1 and 2 and keep their own key.

## 3. Layers and pipeline

| # | Layer | Contents | Module | Rules |
|---|---|---|---|---|
| 0 | Stores | GitHub, Jenkins, files on disk | external, mcp-workspace caches, `jenkins_operations`, `workflows/vscodeclaude` | Read only through sources; written only through actions and cycles (§5.1). |
| 1 | Raw facts | `Fact[T]` per part per issue; `HubSnapshot.issues` | `hub/core/sources/*` | Read-only, typed per part (below), no interpretation beyond parsing. |
| 1b | Reference data | repo registry, label catalogue, `me` (`get_authenticated_username()`, cached per process via `_cached_login`, verified), settings | `hub/core/repos.py`, `config/label_config.py`, `hub/core/settings.py` | Reference data is loaded once per publish: the label catalogue (read from disk once per process) before the link-index builders, the registry rebuilt on a config.toml mtime change, settings on change. `me` is a global fact of the `issue_cache` source (`ME`; `None` until known). All in `AssessContext`. |
| 1c | Row memory | `RowMemory` per issue (below) | `hub/core/memory.py` | Written only by the engine; read by contributors through `AssessContext`. |
| 2a | Cross-row facts | `LinkIndex`: open-issue graph, inverted blocking, parents, components, epics, next-in-epic, next-to-pick | `hub/core/links.py` (H1a: type and pipeline slot, empty graph; F5: graph) | Pure function of layer 1 + 1b over all cached issues of the shown repos, computed **before** the row selectors. |
| 2b | Per-row facts | resolved status, holds, PR flags, mismatch, attention, next action, priority, tasks | `hub/core/assess/*` contributors | Pure; one contributor per concern; attention = max; reasons append. |
| 3 | View | `RowView`, `GroupNode`, column cells, footer items | `hub/core/model.py`, `columns/`, `footer/` | Pure functions of layer 2; front-end agnostic (N-03). |
| 4 | UI | Qt roles, tint, greying | `hub/ui` | Renders the snapshot; never decides. |

**Pipeline per publish:** merge source results → update `RowMemory` from them → Show filter (repos with Show off drop out) → label catalogue load (`load_label_catalogue()`, once) → `LinkIndex` → pre-assess pass (G2's `status_rows` over the sessions, assessments, launch preview and `to_be_deleted`, `repo_filter=None`; the raw result is published as the `STATUS_ROWS` global fact, duplicate sessions keep two rows) → `AssessContext` → row selectors of the view mode's scope (read the `LinkIndex`) → `assess_row` per row → highlight stage (sets `dimmed`) → filter stage (drops rows) → grouper (maps each row to its group: `LinkIndex.components`, then `LinkIndex.closed_groups`, then the row's own key) → footer segments → `HubSnapshot` → `on_snapshot`. After publish the engine records `status_first_seen_at` for changed statuses. A filter or view-mode change re-runs from the row selectors, without a poll.

**Storage of facts.** The engine stores row facts and global facts per producer (source, cycle or action) — the part → source map that staleness needs is the storage itself. A source's row facts are stored under the source's name (`SESSIONS = PartKey("sessions")`); global parts carry their own names (`LAUNCH_PREVIEW` and `ME` from `issue_cache`, `SESSIONS_SUMMARY` from `sessions`). `STATUS_ROWS` is derived by the engine in the pre-assess pass, not produced by a source; it is stale when `SESSIONS` or `LAUNCH_PREVIEW` is stale.

| Global part | Payload | Producer |
|---|---|---|
| `ME` | `str` (GitHub login) | `issue_cache` |
| `LAUNCH_PREVIEW` | `LaunchPreview` (§4.8) | `issue_cache` |
| `SESSIONS_SUMMARY` | `int` (session count of the last good read) | `sessions`; lets the pure `next_action` contributor tell "sessions never succeeded / in error" (`retrying — see tooltip`) |
| `STATUS_ROWS` | `tuple[StatusRow, ...]` | engine (pre-assess pass) |
| `LAUNCH_CAPACITY` | `LaunchCapacity(current, max_sessions)` | `interactive_launch` cycle; kept from the previous snapshot on a rate limit or a stopped run; read by the `sessions` footer segment and the `interactive_session` contributor |

**`SourceResult`** (`hub/core/results.py`): `facts` (row facts under the source's name), `issues` (replacement `IssueData`, newest read wins), `removed_issues`, `global_facts` (updated per key for sources, replaced as a whole for cycles), `repo_fetched` (repo → its `last_fetched`; the repos listed here have their issue set replaced) and `repo_errors` (repo → error text, the repo's `RepoState.error`; e.g. `failed_repos` of `build_cached_issues_by_repo`, or a shown repo missing from the result — its previous facts stay), `memory` (per-issue `RowMemory` updates). Source, cycle and action results all go through one merge.

**View modes** (D-04, R-05; `hub/core/view_modes.py`):

```python
Scope = Literal["active", "groups", "all"]          # which row selectors run
Highlight = Literal["colours", "active", "next"]    # which rows are not dimmed

@dataclass(frozen=True)
class ViewMode:                                     # registry VIEW_MODES; toolbar list in `order`
    id: str; label: str; order: int; scope: Scope; highlight: Highlight
```

| Mode | `scope` | `highlight` | Step |
|---|---|---|---|
| Active | `active` | `colours` | H1a |
| Active groups | `groups` | `colours` | F5 |
| Next tasks in groups | `groups` | `next` | F5 |
| All | `all` | `colours` | H1a |

Scopes: `active` = the `active` selector (+ the `pinned` and `starred` selectors, F11), which also picks every `AssessContext.status_rows` key with cached `IssueData` (session rows and launch rows); `groups` = `active` plus every open member of a `LinkIndex` component that has an active row (F5's selector; epics and not-started members included); `all` = every open cached issue of the shown repos (H1a's `all_open`). Every scope also runs the `extra_labels` selector (`hub/core/rows/extra_labels.py`, R-111): open cached issues carrying a label from `hub.json` `view.extra_labels` (casefolded); nothing is fetched. A row it alone picks (`selected_by == ("extra_labels",)`) is a context row, like a pinned or starred one. Every scope also runs the `kept_merged` selector (`hub/core/rows/merged.py`): closed issues this run saw open and active (`RowMemory.seen_active_open`) that were merged — label `merged`, or a remembered `RowMemory.last_pr_number` — and not dismissed. Kept rows are context rows: greyed in every mode, `Attention.NONE`, ranked last. Kept rows and closed session rows sit in their work group by `LinkIndex.closed_groups` (§2 "Closed issues in the cache"); they are standalone only when no rule places them. Highlight → `dimmed`: `colours` none; `active` = `context`; `next` = `key not in links.next_to_pick`; kept rows in every mode. An unknown saved `view_mode` (step not merged) falls back to `active`.

**Cost rule.** Cheap contributors (status, holds, links, label attention, priority) run for every row of the scope. Expensive sources (PR health, Jenkins builds) cover only issues the `active` selector picks, in every mode. The `sessions` source is not one of them: it reads the whole sessions file every 10 s, independent of the scope. The issue cache already holds every open issue (verified mcp-workspace `cache.py`: full refresh lists `state="open"` without filters or limit), so All adds no GitHub calls.

**Typed parts** (replaces the earlier draft's `parts: Mapping[str, Fact[Any]]`, `cells: Mapping[str, Any]`, `global_facts: dict[str, Any]`). A feature declares its keys in its own module, so no step edits a central dataclass (D-97):

```python
@dataclass(frozen=True)
class PartKey(Generic[T]):              # also used for footer parts
    name: str                           # a source's row part: == FactSource.name;
                                        # global / derived parts have their own names

@dataclass(frozen=True)
class CellKey(Generic[T]):              # per-row view values set by contributors
    name: str

@dataclass(frozen=True)
class RowFacts:
    key: IssueKey
    repo: RepoRef
    issue: Fact[IssueData]
    def get(self, key: PartKey[T]) -> Fact[T] | None: ...
    # the parts live in a private field (`_parts`), not a public storage field;
    # read them only through get()

# e.g. hub/core/sources/jenkins.py
JENKINS: PartKey[JenkinsPart] = PartKey("jenkins")
```

| Key | Payload | Declared in | Step |
|---|---|---|---|
| `SESSIONS` | `tuple[SessionPart, ...]` (§4.8) | `sources/sessions.py` | H1a |
| `LAUNCH_PREVIEW` | `LaunchPreview` (§4.8) | `sources/issue_cache.py` | H1a |
| `LAUNCH_OUTCOMES` | `tuple[LaunchOutcome, ...]` (§4.8), row facts of the `interactive_launch` cycle (part name = cycle name) | `cycles/interactive_launch.py` | F1 |
| cycle global `LAUNCH_CAPACITY` | `LaunchCapacity(current, max_sessions)` — sessions N / max of the last cycle run | `cycles/interactive_launch.py` | F1 |
| `JENKINS` | `JenkinsPart` (§4.7) | `sources/jenkins.py` | F2 |
| `PR` | `PrPart` (§4.6) | `sources/pr_health.py` | F3 |
| footer: `EXECUTORS`, `CPU`, `RATE_LIMIT` | `JenkinsExecutors(summary: ExecutorSummary, waiting: BuildInfo \| None, capacity: int \| None, polls: PollHistory \| None, repo_nodes: tuple[tuple[RepoName, frozenset[str] \| None], ...])` (hub-side wrapper; `repo_nodes` = per repo with an `executor_job_path`, the agent nodes its job's newest read build ran on, `None` = not known, empty = built-in node only; `capacity` = configured `coordinator.executor_capacity`, `None` when unset or invalid; `polls` = the source's live history of the last 30 `get_executor_summary` response times in ms, `None` = failed poll, cleared when the client is rebuilt, not compared — a deliberate mutable exception to the immutable snapshot: a failed poll raises and cannot publish a new value, so the footer reads this live history during an outage; readers read `polls.values`, an immutable tuple swapped as a whole, once per render; `summary.offline_nodes` feeds the `agents_offline` segment; `Fact(None)` = Jenkins not configured), `float`, `Mapping[str, RateLimitStatus]` | `sources/jenkins.py`, `sources/cpu.py`, `rate_budget.py` | F2, F14 |
| global `REPO_ALERTS` | `Mapping[RepoName, RepoAlertsEntry(alerts: RepoAlerts \| None, error: str \| None)]` — open security alerts (Dependabot, secret scanning, code scanning) of the repos shown at read time; `alerts=None` until a read succeeded, `error` = last read error (previous alerts kept). Footer-only source: read once at start through the shared alerts cache, then only on full polls (Shift+F5, the dialog's Refresh), forced | `sources/repo_alerts.py` | #1923 |
| global `FINISHED_BUILDS` | `tuple[FinishedBuild, ...]` — builds finished after hub start, kept 2 h; each entry carries its `log_label` and, for `failure` / `unstable` / `aborted`, the scrubbed `excerpt` (`LogExcerpt`) | `sources/jenkins.py` | F2 |
| global `STARTED_BUILDS` | `frozenset[tuple[IssueKey, str]]` — `(issue, step)` queued or running, appeared after hub start / first read of the job path; leaves when neither is seen | `sources/jenkins.py` | #1725 |
| cells: `TASKS`, `PR_CELL`, `JENKINS_CELL` | `TaskCount \| None`, per column; `JENKINS_CELL` carries `excerpt` (the shown build's `LogExcerpt` or `None`), shown in Details… and the tooltip `log:` line | the contributor's module | T1, F3, F2 |
| cell `SESSION_CELL` | `SessionCell` — the row's session data plus `open_mode` (`workspace \| launch \| intervention \| None`) and `can_delete`, read by the Open session / Force-delete actions; `dirty_reason`, `launch_interactive` and `queued` feed the Next Action texts and the Assign to me confirm; `text` is the Session column text (`folder gone` for a closed session whose folder no longer exists); `decision_lines` holds the sole live session's `Decision: <action> — <reason>` line from `decision_after_wait` (the decision once the 5-minute wait is over), plus the 5-minute rule line under a delete, appended to the Session tooltip | `assess/interactive_session.py` | F1 |
| cell `TURN_CELL` | `str` — the Turn glyph (👤 👥 ⏳ 🤖 ⏸ ✓); absent when no turn applies. Set by the `next_action` contributor from the branch that picks the text, and by `build_pr_rows` on PR rows (👤 when I am the author or a requested reviewer, 👥 for `waiting for @<author>`, else none); context rows get only ⏸, when held. Meanings and sort order live in `columns/turn.py` (`TURN_MEANINGS`, `TURN_ORDER`), read by the Turn column and the legend. Not the `WHOSE_TURN` cell (`assess/whose_turn.py`, read by `hub/core/watch`) | `assess/next_action.py` | — |
| cell `ASSIGNEES` | `tuple[str, ...]` — the assignees' logins, `me` for the current user (casefolded match); read by the Assigned to column | `assess/status.py` | — |
| cell `LABELS` | `tuple[str, ...]` — the issue's labels without `status-*` ones, in issue order; read by the Labels column and the label-group lift (`lift_label_groups`); PR rows have none | `assess/status.py` | R-111 |

Pinned and starred (F11) need no cell: a row is pinned when `pinned` (label) and starred when `starred` (this machine's list) is in `row.selected_by` (`rows/favourites.py`, `is_favourite(row)` covers both); the Pinned & starred group and its switch (`filters.show_favourites`, View → Pinned & starred group) read it from there. Switch on: pinned and starred rows pass every Show button and are lifted into the Pinned & starred group. Off: nothing is lifted; these rows stay in their work group or the Pull requests without issue group and go through the Show buttons like any row, none is dropped for being only pinned or starred; a row picked by `extra_labels` and otherwise only by `pinned` / `starred` goes into its Label: X group (R-111). The Title cell prefixes `📌 ` (pinned) and `★ ` (starred), in that order.

`get()` returns `None` when the part does not apply to the issue (source not registered, or the issue is outside its selection, e.g. a closed issue or a parent issue); `Fact.value is None` without error = the source looked and found nothing; `Fact.error` set = the source failed, the old value is kept and its cells grey (N-01).

**`AssessContext`** (built once per publish, after the pre-assess pass): `labels` (label catalogue), `repos` (repo registry), `options: HubOptions`, `settings`, `me: str | None`, `links: LinkIndex`, `status_rows: Mapping[IssueKey, StatusRow]` (the `STATUS_ROWS` rows keyed canonically through the registry; first row per key), `memory: Mapping[IssueKey, RowMemory]`, `global_facts: Mapping[PartKey[Any], Fact[Any]]`, `now`.

**`LinkIndex`** (layer 2a; `hub/core/model.py`, all fields default to empty; filled by the two entries of `LINK_INDEX_BUILDERS`, chained in order: `build_work_groups` in `hub/core/links.py`, then `build_work_order` in `hub/core/links_work_order.py`):

| Field | Type | Contents |
|---|---|---|
| `blocking` | `Mapping[IssueKey, tuple[IssueKey, ...]]` | blocker → the open cached issues it blocks (§4.5) |
| `open_blockers` | `Mapping[IssueKey, tuple[IssueKey, ...]]` | issue → keys of its blockers whose resolved state is open, cached or not |
| `epics` | `Mapping[IssueKey, tuple[IssueKey, ...]]` | epic → children: its `sub_issues` refs in ref order, then cached children (open or closed) found through their `parent` |
| `is_parent` | `frozenset[IssueKey]` | open epics (§4.9) |
| `progress` | `Mapping[IssueKey, tuple[int, int]]` | epic → `(done, total)` (§4.9) |
| `components` | `Mapping[IssueKey, GroupKey]` | open cached issue → its work group (§1) |
| `headers` | `Mapping[GroupKey, IssueKey \| None]` | group → header candidate; `None` = several chain heads or a cycle (§4.9) |
| `closed_groups` | `Mapping[IssueKey, GroupKey]` | closed cached issue → the group its row joins (§2 "Closed issues in the cache"); one entry per closed cached issue, its own key when no rule places it; built in `build_work_groups` |
| `next_in_epic`, `next_to_pick` | `frozenset[IssueKey]` | §4.9 |
| `work_order` | `Mapping[IssueKey, WorkOrder]` | issue → `WorkOrder(position, blocks_count, on_critical_path, in_cycle)`: 1-based position within its component, open issues transitively waiting behind it, on a longest chain, in a dependency cycle. Ranked by `rank_work` (mcp-workspace, via `workflow_utils/work_order.py`) per component with ≥ 2 non-parent nodes; parents and lone issues have no entry. Edges from `open_blockers`; an open blocker outside the component, or one known only by the `blocked_by_open` count, ranks the issue as blocked. No extra GitHub requests |

**`RowMemory`** (memory only, lost on restart; must be harmless to lose):

| Field | Type | Set / cleared | Read by |
|---|---|---|---|
| `status_first_seen_at` | `tuple[str \| None, datetime] \| None` — the `(status, time)` pair | engine, when the resolved status differs from the stored one; at hub start = start time for every status present | F2 M1 / M2 grace (3 min, D-05) |
| `pending_label` | `PendingLabel(label, build: BuildKey, build_end) \| None` | set by the Jenkins source's memory-update function when a build of the issue finishes with a log label (F2); cleared by the same function once an issue **read** is newer than `build_end` — `issue_read_at = max(RowMemory.refreshed_at, the repo's last_fetched)` through `current_status(..., updated_at=None)` (`jenkins_operations`); the issue's `updated_at` is never used (the build writes the label before it ends) — or when a hub label write lands | `status` contributor (overlay) |
| `refreshed_at` | `datetime \| None` | quick refresh completed (F2, F7) | F2 M1 / M3 (issue read after the build end) |
| `last_build` | `BuildInfo \| None` | newest build seen for the issue; kept after it leaves the Jenkins window | `jenkins_cell` contributor (Jenkins column); the F2 M1 reason line and M3 read `JenkinsPart.finished_by_step` instead |
| `build_excerpt` | `BuildExcerpt(build: BuildKey, excerpt: LogExcerpt) \| None` | set by the Jenkins source's `excerpt_update` when a problem build (`failure` / `unstable` / `aborted`) of the issue finishes; never cleared | `jenkins_cell` contributor, only for the build it shows (`JenkinsCell.excerpt`) |
| `busy` | `str \| None` | pending row action (`refreshing…`, `merging…`); set on the caller's thread by `run_action`, cleared when the action's result is merged | `RowView.busy`; repeat clicks ignored (F7) |
| `seen_active_open` | `bool`, default `False` | set by the engine after every full build for open scope rows the `active` selector picked; reset by Dismiss merged/closed issue and View → Clear merged rows; a closed issue never sets it again, a reopened one does | `kept_merged` selector |
| `last_pr_number` | `int \| None` | set by the `pr_health` source (`SourceResult.memory`) to the last open PR number it reported; never cleared, not by a result without a PR nor by an errored one | `kept_merged` selector; `pr_cell` (`#<pr> · merged`) |
| `pr_unchanged_since` | `datetime \| None` | set by the `pr_health` source (`SourceResult.memory`): since when it has reported an equal `PrHealth` for the key (the source's `_Entry.since` / `_PrEntry.since`; reset to now when the value changes); written with `last_pr_number` for issue keys whose health has an open PR, and for PR-row keys with a health; never cleared | PR tooltip "unchanged since <local time>" (`pr_cell` on rows with an open PR, `pr_rows`) |

**Kept merged rows.** A row the `kept_merged` selector keeps stays until one of: the row action **Dismiss merged/closed issue** (`dismiss_merged`; kept rows only, never open issues or closed session rows), the global action **View → Clear merged rows** (`clear_merged`; every kept scope row), or a hub restart. Both actions reset `seen_active_open`. Nothing persists across restarts; there is no timer. The `issue_cache` source passes the kept and active keys to `build_cached_issues_by_repo` (`extra_issues`), so kept rows survive a full cache refresh. A kept row sits in its work group (`LinkIndex.closed_groups`): under its parent, else with a directly linked open issue, else standalone.

Notifications (F11) compare the new snapshot with the previous one; no extra memory. Source-internal memory stays in its source and is also harmless to lose: the PR source's last `PrHealth` and next re-assess time (F3), the Jenkins source's previous listing and set of parsed builds (F2).

**One status owner.** H1a's `status` contributor (order 100) resolves the status once: `pending_label` (if set) replaces the issue's `status-*` labels, else the cached labels. Every later contributor (kind, holds, PR flags, mismatch, attention, priority, next action) reads the resolved status from the draft, never `IssueData.labels`. Sources still select on cached labels (the overlay lives only seconds).

## 4. Field catalogue

### 4.1 Repo (`RepoRef`, settings)

| Field | Type | Source | Shown / used | Req |
|---|---|---|---|---|
| `name`, `full_name`, `repo_url` | `str` | config.toml (verified), `full_name` derived | Repo column / tooltip; F12 link | R-10, R-101 |
| `executor_job_path` | `str \| None` | config.toml, optional (`None` when unset) | Jenkins query paths | R-32, R-74 |
| `order` | `int` | section order | priority ties (F5) | R-23 |
| `auto_merge` | `bool`, unset = off | config.toml (verified) | repo dialog read-only | R-64 |
| `update_issue_labels`, `post_issue_comments` | `bool`, unset = on (`is not False`, verified `repo_config.py`) | config.toml | merge honours them (F9) | R-42 |
| `show`, `interactive`, `bot` | `bool`, default on / on / on (a repo without `executor_job_path` stays out of the bot set unless `bot` is saved `true`) | `hub.json` `repos.<name>` (H1a, incl. Show; entries F1, F4) | dialog checkboxes; Show off = no polling, no rows | R-60 |
| `chore_label` | `str`, default `chores` | `hub.json` `repo_extras.<name>.chore_label` (F12) | repo dialog | R-102 |
| `local_path` | `Path \| None` | config.toml `[coordinator.repos.<name>]`, optional; `RepoRef.local_path` (F12) | repo folder when set, open-only: VS Code on the clone, no git setup, nothing written; Verify disabled | R-103, R-104 |
| repo folder | `Path` | `local_path`, else `<workspace_base>/<sanitize_folder_name(section)>_repo`, cloned on the first Open session (F12, D-19) | Verify `--project-dir` (standard folder only); no-issue session folder | R-103, R-104 |
| `last_fetched` | `datetime \| None` | issue cache `last_checked` via `get_issue_cache_last_checked` (verified); moved by any process's poll | footer per repo; staleness of the repo's issue facts (age > 3 × poll interval → greyed rows) | R-16, N-01 |
| `RepoState.error` | `str \| None` | registry (section cannot be loaded), `issue_cache` source (`failed_repos` of `build_cached_issues_by_repo`, or a shown repo missing from its result; previous facts stay) | footer per repo | R-16, N-01 |

### 4.2 Issue (`IssueData`, verified)

Polled per shown repo: incremental (default 70 s, D-08), full (`cache_refresh_minutes`), quick refresh of one issue (`refresh_issue_in_cache`). Closed issues: §2.

| Field | Read by | Req |
|---|---|---|
| `number`, `title`, `url` | Issue / Title columns, `open_issue` | R-10, R-50 |
| `state` | row selection (closed only with a session or through `kept_merged`), `LinkIndex` node set | R-01 |
| `labels` | status resolution, holds, epics, pinned, `extra_labels` selector, `LABELS` cell | R-11, R-20, R-111 |
| `assignees` | `assignment` | R-01, R-03 |
| `updated_at` | priority ties; PR and branch slot fingerprints (verified) | R-23 |
| `body` | `tasks` (T1) | R-110 |
| `base_branch`, `base_branch_error` (set on the list path too, verified mcp-workspace `manager.py:328`) | not used: F9 takes the merge base from the PR's own `base_branch` | — |
| link fields | §4.5 | R-12..R-23 |

`updated_at` does not move on link changes (mcp-workspace #431) nor on local cache label patches (verified `cache_labels.py`). Not available: `closed_at`, `state_reason`, milestone, label colours.

| Derived | Type | Derivation | Shown as | Req |
|---|---|---|---|---|
| `assignment` | `Literal["me", "other", "none"]` | `assignees` vs. `me` | Show unassigned filter | R-03 |
| `tasks` | `TaskCount(open, total, open_items) \| None`; `None` = no checkbox; `open_items` = stripped text after the checkbox of each open task, in body order | `count_tasks(body)` (`hub/core/tasks.py`), stored as the `TASKS` cell | Tasks column, hidden by default | R-110 |

### 4.3 Status

**Label spec** (`labels.json` `workflow_labels[]`, one bundled file, loaded once per process by `load_label_catalogue()` in `config/label_config.py`, the only reader of the file; a file that breaks a rule fails to load with `ValueError`). Fields the hub reads:

| Field | Type | Used by |
|---|---|---|
| `internal_id`, `name`, `description`, `color` | `str` | code rules by id; Status cell text, tooltip, chip colour (`ColumnSpec.chip`; `color` never decides attention, D-22) |
| `category` | `"human_action" \| "bot_pickup" \| "bot_busy"` | `category` filter, mismatch |
| `failure` | `bool`, default `False` | `StatusInfo.failure`; priority rank 2 |
| `vscodeclaude.commands` | `list[str]`, optional (absent on `merged`, verified) | `StatusInfo.session_eligible` = non-empty; priority rank 1 |
| `vscodeclaude.requires_branch` | `bool` | "Needs branch" |
| `attention` | `"yellow" \| "red" \| "dark_red" \| None` (planned: F3) | attention contributor |
| `flow` | `int`, optional | `StatusInfo.flow`; Status column sort: by `flow`, then prefix, then the work-order position (`LinkIndex.work_order`); without `flow` after all others; rows without a position follow the positioned rows of the same status |

**Resolution** (the `status` contributor, §3):

| Field | Type | Derivation | Shown as | Req |
|---|---|---|---|---|
| `status_labels` | `tuple[str, ...]` | `pending_label` if set, else `[n for n in labels if n.startswith("status-")]` (rule of `config/label_config.py::status_labels`) | Status tooltip when 2+ | R-47 |
| `status` | `StatusInfo \| None` | the single entry of `status_labels` found in `labels.json`; `None` when none, several or unknown — the latter two add a dark red reason | Status column; double-click → `refresh_issue` (F7) | R-11, R-51 |
| `short` | `str` (`"01"`, `"17f-tasks"`) | `name.split(":")[0].removeprefix("status-")` | Status prefix | R-11 |
| `category` | label `category` or `None` | — | Show bot / human | R-02 |
| `dispatch` | `WorkflowConfig \| None` | `WORKFLOW_MAPPING[name]` (verified; lives in `config/workflow_mapping.py`, F15) | mismatch rules | R-31 |
| `pr_range` | `bool` | `internal_id` in F3's list | `no PR: branch …` why-line and held-rule gate | R-40 |

`status-01b` has no field of its own: the `awaiting_blocker` contributor (order 320, F13) checks `internal_id == "analysed_awaiting_blocker"` inline (R-106).

### 4.4 Holds

| Field | Type | Derivation | Shown as | Req |
|---|---|---|---|---|
| ignore-label spec | `name`, `color`, `description`, `epic` (planned: G4) | `labels.json` `ignore_labels[]` | tooltip per reason; epics | R-21, R-90 |
| `hold_reasons` | `tuple[LabelHold(name, color, description) \| BlockerHold(ref: IssueRef \| None), ...]` | one `LabelHold` per ignore label, except an `epic: true` label on an `is_parent` issue; one `BlockerHold(ref)` per `LinkIndex.open_blockers` key ("blocked by #N (owner/repo)"), plus "+K more" when the count exceeds the known blockers; one count-only "blocked by N" (`more=N`) while no blocker is known (F5) | why-lines; the Blocked by column reads the `BlockerHold`s (short refs, `+K more`, or `N open` from the count-only reason) | R-10, R-21 |
| `held` | `bool` | `bool(hold_reasons)` | `🛑` Title prefix for an open blocker (`BlockerHold`); `⏸` in the Turn column (`TURN_CELL`) for any hold, the Issue cell text has no marker; the Issue tooltip lists only label holds (`⏸ label "<name>" — <description>`), then the URL; no launch or bot action (a session row keeps its vscodeclaude decision) | R-20, R-21 |

Rule: **the hold decision uses the count** `blocked_by_open` (`has_open_blocker`, verified), as the coordinator and vscodeclaude do; refs only explain it. `blocked_by_open is None` adds the why-line "dependencies unknown", never a hold reason.

### 4.5 Links

| Field | Type | Source / derivation | Freshness | Req |
|---|---|---|---|---|
| `blocked_by_open`, `blocked_by_total`, `blocking_total` | `int \| None`; `None` = summary missing (verified) | `issue_dependencies_summary` | poll; open blocked issues and `is:blocked` hits re-read on every incremental refresh (verified `cache_dependencies.py`) | R-20 |
| `blocked_by` | `list[IssueRefData] \| None`; `None` = not fetched | MW1 | listed for open issues with `blocked_by_total > 0`, re-listed when counts change | R-21, R-22 |
| `sub_issues_total`, `sub_issues_completed` | `int \| None` | MW1 | poll | R-13 |
| `sub_issues` | `list[IssueRefData] \| None` | MW1 | open parents with `sub_issues_total > 0` | R-12 |
| `parent` | `IssueParentData \| None` | MW1 `IssueParentData {repo, number}` (no state), from the list payload | poll | R-12 |
| `IssueRefData` | `{repo_full_name, number, state}` | MW1 | as of the referencing issue's listing | — |
| `blocking` | `tuple[IssueKey, ...]` | `LinkIndex`: inversion of the open issues' `blocked_by` refs whose resolved state is open, across shown repos (D-17); the blocker key may be an uncached issue | per publish | R-21, R-23 |
| `open_blockers` | `tuple[IssueKey, ...]` | `LinkIndex`: an open issue's `blocked_by` refs whose resolved state (`ref_state`) is open, in ref order | per publish | R-21 |
| `ref_state` | `str` | the referenced issue's own cached `state` when cached, else the ref's `state` | per publish | R-22 |

`blocking_total` is not used: it counts closed blocked issues too and the blocker is never re-read (MW1), so it goes stale.

### 4.6 Pull request (`PrPart`)

Source: F3's `pr_health` source (`hub/core/sources/pr_health.py`) calls G3's read-only `assess_pr(..., first_hit_only=False) -> PrHealth` for every displayed, open issue at any status, held ones included: the issue rows of `snapshot.scope_rows` (`displayed_issue_keys`, before Show toggles and column filters), whatever selector listed them, context rows included; parents (`links.is_parent`) are skipped, since child PRs mention their epic. A view switch re-publishes without a poll, so newly shown rows get their PR cell on the next `pr_health` run. Outside the PR range, an issue with no status-91 event has no review watermark, so every non-❌ comment and every changes-requested review counts as new (accepted). Final results come from the PR cache slots (fingerprints start with the issue's `updated_at`, kept up to 6 h; open-PR list re-fetched after 60 s; non-final results never stored; verified `caching/pull_requests.py`). The source keeps the last `PrHealth` and re-assesses a PR with a non-final result at most every 2 min. Refresh issue marks the key: the next `pr_health` run re-assesses it regardless of `next_due`, loading `PullRequestCache` with `bypass_prs` and invalidating the branch entry; branch CI of an issue without a PR is not bypassed and is served until the branch's run marker moves; marks are put back when the run does not end `DONE`. Without an open PR (also after a failed PR lookup), `_check_ci` reads CI through `PullRequestCache.branch_ci_status(branch)`: keyed by branch, fingerprint = the branch's run marker, only final results and "no runs" are stored; a no-PR result is never final, so the same 2-min throttle applies to those issues.

The part payload is G3's `PrHealth` as merged: branch, `branch_status` (`found` / `not_found` / `ambiguous`), `pr_number`, `pr_author`, `head_sha`, `draft`, `base_branch`, `mergeable_state` (conflict = `dirty`), `ci_status` / `ci_conclusion` with `ci_failed` / `ci_running`, `author_trusted`, `alerts` / `alerts_final`, `trusted_feedback`, `untrusted_feedback`, `approved` (`None` until MW3 W-6), `ci_run_url` (the latest CI run's URL, with a PR or for the branch), `alerts_skipped` (`AlertsResult.skipped`: HTTP 403 / 404, code scanning off or not accessible), `trusted_threads` / `trusted_changes_requested` / `trusted_comments` / `trusted_comment_reviews` (counts behind `trusted_feedback`, same trust and watermark filter, so `trusted_feedback` is true iff their sum is > 0; `trusted_comment_reviews` counts trusted "Comment" reviews, `[bot]` and untrusted ones are dropped and never reach `untrusted_feedback`), `review_watermark` (issue rows: start of the current review round when it filtered the changes-requested reviews, comments and "Comment" reviews; PR rows: the handled watermark of `prs.comments_handled` (§4.12) it was computed with, filtering the comments and "Comment" reviews only, tooltip "newer than marked handled"; `None` = every standing item counts, and the tooltip then drops the "newer than …" part), `requested_reviewers` (logins from the open-PR list, issue rows and PR rows alike; flag `review requested`), `ci_run_count` (runs behind the aggregate CI of the head, `len(run["run_ids"])`; tooltip `N CI runs on the head: …`), `lookup_error: tuple[str, ...]` (failed checks, incl. a failed CI lookup on the no-PR path). No PR URL, no `assessed_at`, no `updated_at`; the assessment time is `Fact.fetched_at`. The source keeps, per key, since when the value has stayed equal and hands it to the rows as `RowMemory.pr_unchanged_since` (§3), so the time never enters `PrHealth` and row equality holds.

Hub-derived fields live in F3's `PR_CELL` (`hub/core/assess/pr_cell.py`):

| Field | Type | Derivation | Shown as | Req |
|---|---|---|---|---|
| `url` | `str` | `RepoIdentifier.from_repo_url(repo_url).https_url` + `/pull/<n>` (no URL in `OpenPullRequest`, verified) | `open_pr` | R-40 |
| `ci_state` | `Literal["none", "running", "success", "failure"]` | from `ci_status` / `ci_conclusion`: `"none"` → none; `ci_running` → running; `ci_failed` → failure; completed + `success` → success | flag | R-41 |
| `flags` | `tuple[PrFlag, ...]` (`text`, `source`, `label`; `shown` = `label or text`) | worst first, built in order, not sorted: the status flags `merge failed` / `merged` (`PrCellContributor`), then for an open PR, issue rows and PR rows alike, `health_flags(health)`: `untrusted PR author`, `untrusted feedback`, `merge conflict` (label `conflict`), `CI failing`, `code-scanning alerts` (final only, label `N alert(s)`), `changes requested` (label `N changes requested`), `unresolved threads` (label `N thread(s)`), `comments` (label `N comment(s)`), `behind base`, `blocked`, `unstable`, `review requested` (`requested_reviewers`, source `waiting for @a, @b`), `draft`, `CI running`, `mergeability pending` (`unknown`), `CI passed`, `approved`. `behind base` / `blocked` / `unstable` never on a draft, otherwise whatever the CI state. `text` is the stable filter value (no counts), so the PR column's filter values and word matches (`CI failing`, `CI running`) stay stable; counts go into `label` and `source`. CI sources read `N CI runs on the head: <conclusion>` / `: not all completed` / `: success` (`ci_run_count`; without a count `CI runs on the head: …`). Without an open PR: `CI failing` / `CI running` of the branch after the status flags. No auto-merge flag | cell text `#n · ` + `shown` of `shown_flags(flags)`, which drops `CI passed` / `approved` while any other flag except `merged` is present; tooltip `<text>: <source>` for every flag | R-41 |
| `ci_run_url` | `str \| None` | `PrHealth.ci_run_url` (open PR or branch-only cell) | tooltip `CI run: <url>`; "Open CI run" target of a cell without an open PR | R-41, R-50 |
| `notes` | `tuple[str, ...]` | `health_notes(health, since)`: "alerts not checked: code scanning off or not accessible (HTTP <code>)" when `alerts_skipped` is set; "unchanged since <local time>" from `RowMemory.pr_unchanged_since`, only on cells with an open PR | tooltip-only lines, after the flags | R-41 |
| `merge_failed`, `merged` | `bool` | status `internal_id` `merge_failed` / `merged`; `merged` also for a kept row with a remembered PR. A `merged` row without an open PR shows `#<pr> · merged` with `number = RowMemory.last_pr_number` and the URL `/pull/<pr>`, else `merged`. A kept row ignores any leftover `PR` fact (never `merge_ready`). Limitation: `IssueData` has no merge info, so an issue closed by hand after its PR closed unmerged, or one whose PR was resolved by mention to another PR, can show `#<pr> · merged` | state | R-41 |
| `merge_ready` | `bool` | `ci_status == "completed"` and `ci_conclusion == "success"`, no conflict, not draft, `mergeable_state` not `behind` / `blocked` (F9 skips the rebase) / `unknown`, empty `lookup_error`, alerts final and empty, no trusted feedback, not held; owned by F3's PR cell; F9 consumes it and guards the merge with the current `pr.head_sha` | Next Action `ready to merge`; context-menu Merge | R-42 |
| `mergeable_state` | `str \| None` | `PrHealth.mergeable_state` of an open PR (issue rows and PR rows); `None` without an open PR | read by later consumers | R-41 |
| `escalation_target` | `str \| None` | `escalation_target(health)` (`workflows/pr_health/assess.py`, the coordinator's own function): `merge_conflict`, `failing_ci`, `pr_review_comments` or `None`; set on issue rows with a PR health (also a branch with failing CI and no PR), `None` on label-only cells and on PR rows | status-10 Next Action, attention, hand-to-bot actions | R-41 |
| `bot_on` | `bool` | the row's repo is in `cycle_repos("bot", …)` (Launch bot on, not `--no-launch`); computed once in the `pr_cell` contributor; `False` on PR rows | attention colour, hand-to-bot confirm text | R-41 |

Attention from PR health: §4.10 and F3's mapping table.

**Open PRs without an issue row.** The same source publishes the global fact `OPEN_PRS: PartKey[OpenPrs]` (`hub/core/sources/open_prs.py`): `OpenPrs(rows: tuple[PrRowData, ...], open_numbers: Mapping[str, frozenset[int]])`. A PR is in an issue row iff a selected issue of its repo holds its number (`_Entry.last_pr`, kept after a failed branch / PR lookup); every other open PR of a shown repo that `prs.unlinked` (§4.12) or a starred entry picks becomes a `PrRowData` (key, title, url, author, assignees, draft, head branch, `selected_by`, `for_issues`, `health`, `error`, `same_repo`, `requested_reviewers`: the requested reviewers' logins, default `()`, read for the PR row's Turn), assessed by `assess_open_pr` and throttled like issues. Details: [data-inventory/pr.md](data-inventory/pr.md) "PR rows".

### 4.7 Jenkins (`JenkinsPart`, footer)

Source: one tree query per poll (5–10 s) for every running build plus the newest N finished builds of all repos' executor jobs (planned: G5 `get_builds_overview`). The query also reads the build parameters (`actions[parameters[name,value]]`), so every build carries its `LABEL` from the moment it is queued — also while it waits for an agent and has no display name yet (planned: G5; verified that dispatch sets `LABEL`, `coordinator/core.py`).

| Field | Type | Derivation | Shown as | Req |
|---|---|---|---|---|
| `BuildInfo` | `job_path`, `number`, `status` (`VALID_STATUSES`), `timestamp`, `duration_ms` (`None` while running), `url`, `display_name` (verified) + `label: str \| None` (planned: G5) | Jenkins | tooltip | R-30 |
| `repo_name`, `issue`, `step` | `str`, `int`, `str` | parsed from `label`, else from `display_name` (`parse_build_name`, G5); `repo_name` → `RepoRef` via the registry | build → row | R-30 |
| `waiting` | `bool` | running and `is_unnamed(display_name, number)` (verified) | Jenkins cell `#412 · waiting`; footer | R-30, R-32 |
| `queued` | `frozenset[str]` | steps of the queue items whose `LABEL` names the issue (G5 `ExecutorSummary.queued_labels`); truthy = queued | mismatch (a queued build of the label's step counts as running) | R-31 |
| `newest` | `BuildInfo \| None` | newest build of the issue in this poll; `None` while it only waits in the queue (no memory fallback — the `jenkins_cell` contributor falls back to `RowMemory.last_build`, finished builds only) | Jenkins cell; double-click → `open_console` | R-30 |
| `running` | `BuildInfo \| None` | newest build of the issue with status `running` in this poll, also when a newer build already ended | mismatch contributor (running build of M2 / normal / M1); F3 `auto_merge_pending` | R-31, R-41 |
| `finished_by_step` | `Mapping[str, BuildInfo]` | newest finished build per step; the mismatch contributor picks the step of the resolved status label | mismatch | R-31 |
| `log_label` | `str \| None` | computed with the excerpt by `read_log(text)` (one scan) on the cached console log of a finished build | tooltip; sets `RowMemory.pending_label` | R-33, R-71 |
| `excerpt` | `LogExcerpt \| None` | the matched log lines of a `failure` / `unstable` / `aborted` build, from the same `read_log` scan, scrubbed; stored in `RowMemory.build_excerpt` and carried by `JENKINS_CELL` | Details… "Jenkins log" section; tooltip `log:` line | — |
| `log_tail` | `LogTail(number, lines, quiet_since) \| None` | `LogGrowth` (`sources/log_growth.py`) on `running` when it has a display name of its own: `get_console_progress` every 5 min (`CHECK_EVERY`), from 0 on first sight, then from the stored offset; last 20 lines (not scrubbed); `quiet_since` set once the log has not grown for `quiet_after` (default 60 min, `JenkinsSource(quiet_after=…)`) at the last completed check; `None` before the first successful check. Progress errors never fail the source | Jenkins cell attention, Details… log tail | #1873 |
| `mismatch` | dark red reason, or a wait line for `bot_pickup` | F2 rules M1–M3 (D-05) through the shared rule function in `jenkins_operations`; none while Jenkins is unreachable | why line | R-31, R-47 |
| quiet build | dark red reason `no log output for N min (#<build>)` | the `jenkins_cell` contributor copies `log_tail` to `JenkinsCell.log_tail` (the typed value `mcp-coder watch` reads) and raises `DARK_RED` once `quiet_since` is set; N counts from `quiet_since` to the assessment time. Details… of the row adds `Jenkins log tail (#<build>, no log output since HH:MM)` with the tail lines, each through `scrub_text` | row tint, tooltip, Details… | #1873 |

Footer: `ExecutorSummary(busy, total, queued, queued_labels, offline_nodes)` (G5; `offline_nodes`: `OfflineNode(name, temporarily, reason)` per offline agent, built-in node skipped, from the same `computer` request; `temporarily` = marked offline in Jenkins, by a person or a node monitor; `reason` = `offlineCauseReason`, else `offlineCause.description` → `agents_offline` segment "Jenkins node <name> offline" / "N Jenkins nodes offline". Per node, with `JenkinsExecutors.repo_nodes`: a repo needs it → red; no repo needs it and all are known → no colour, hidden if marked offline; else → shown, red unless marked offline. Only visible nodes are counted; one tooltip block per node, needed first: state, Jenkins' reason, then the repos that need it and what to do, the repos whose node is not known, or that no repo in config.toml uses it. A job's node is read from the console log of its newest finished named build; no node links to a row), the configured `coordinator.executor_capacity` (`JenkinsExecutors.capacity`, re-read with the client when config.toml's mtime changes; unset or invalid → `None`, not shown), `cpu_percent` (psutil, F2), the Jenkins source's `SourceState.last_ok` ("Jenkins unreachable (last OK HH:MM)").

### 4.8 Sessions (`SessionPart`)

Source: a strict sessions-file loader (planned: G2; raises on a read or parse error instead of returning an empty store as `load_sessions` does, verified `sessions.py`) + `build_assessments(sessions, cached_issues_by_repo, fetch_missing=False)` (planned: G2), every 10 s, local. Read-only: never `apply_assessments`, and no `WindowAsker`, so the poll never starts `code --status`.

`SessionPart = (session: VSCodeClaudeSession, assessment: SessionAssessment, to_be_deleted: bool)`; the row's part is `tuple[SessionPart, ...]` (empty = no session; 2+ = dark red reason). The hub reads: `folder`, `status` (label at launch), `started_at` / `restarted_at`, `is_intervention`; `assessment.verdict`, `issue_state`, `decision`, `git_status`, `to_explain()`.

| Part | Type | Source | Shown as | Req |
|---|---|---|---|---|
| `LaunchPreview` | `(eligible, needs_branch, untrusted)` | G2's preview functions `build_eligible_issues_with_branch_check` and `find_untrusted_launch_keys` (imported from `workflows.vscodeclaude.issues`; not `collect_status`), run by the `issue_cache` source with the issue poll, launchable rows only; skipped while the `sessions` source is in error or the sessions file is unreadable — `LAUNCH_PREVIEW` then keeps its previous value; one uncached body-trust GraphQL call per launchable issue, as `vscodeclaude status` today | Next Action for no-session rows (via G2's `status_rows`), and read directly by Next Action for rows whose session folder is gone (`eligible` may then list an issue that still has a session record) | R-15 |
| `LaunchOutcome` | `(repo, issue \| None, kind, reason, at)`, kind `started \| restarted \| deleted \| would_delete \| removed_missing \| skipped` | the caller-owned `outcomes` list passed to G2's `run_launch_cycle(..., outcomes=...)`, via the `interactive_launch` cycle's row facts; one emitter per action: `restarted` comes from the callers' shared helper `record_restarted` (`session_restart.py`), `removed_missing` only from cleanup; outcomes recorded before a rate limit survive the raise. HOLD and capacity are `skipped`; capacity is repo-level (`issue=None`) | why line | R-83 |

### 4.9 Work group

All from the `LinkIndex` (F5); memory only.

| Field | Type | Derivation | Shown as | Req |
|---|---|---|---|---|
| `key` | `GroupKey` | §1 | — | R-12 |
| `members` | `tuple[IssueKey, ...]` | open members: connected component (union-find on parent and blocked-by edges between **open** cached issues of the shown repos, cross-repo); plus the closed rows mapped to the group by `LinkIndex.closed_groups`. Closed issues that are not rows are not members | the group's subtree, each member under its sub-issue parent (`nest_group`) | R-12 |
| `kind` | `Literal["epic", "chain", "single"]` | epic: a member is an epic (`is_parent`: open, with non-empty `sub_issues`, `sub_issues_total > 0`, or the parent of a cached child; with or without an `epic` label; an epic-flagged issue without children is an ordinary issue, D-20); else chain if 2+ members; else single | group row | R-12, R-90 |
| `header` | `IssueKey \| None` (`LinkIndex.headers`) | the top-most epic (no parent in the group; ties → smallest key), else the single chain head (blocks others, not blocked); `None` for several chain heads or a cycle | first row when it is a row at the top of the nested tree, the group's other top-level members joining its children; label-only (`GroupNode.row = None`) when the header issue is not such a row (`#N <title>`), or when there are several heads or a cycle (`linked issues`). A non-row parent with rows below is a label-only node `#N <title>` at any depth. A group with only closed rows (e.g. a closed epic's kept rows) gets a label-only `#N <title>` header, without a progress summary, when the header issue is not a row | R-12 |
| `progress` | `tuple[int, int] \| None` | `(done, total)` over the epic's children (`LinkIndex.epics`) by resolved ref state (`ref_state`), not the payload counts; includes closed cached children whose `parent` points to the epic; refs into unconfigured or unshown repos count by their ref state | `(3/10)` after the title of every parent row (`progress` cell) and after label-only nodes at any depth (`GroupNode.summary`) | R-13 |
| `next_in_epic` | `frozenset[IssueKey]` | children of open epics that are open, not started (the `default: true` status, i.e. 01, or none), without an open blocker by count, not label-held and not `is_parent` | priority rank 4 | R-22, R-23 |
| `next_to_pick` | `frozenset[IssueKey]` | ready (open, not started, no open blocker by count), not label-held, not `is_parent` (a standalone issue is a chain of one); `next_in_epic` is a subset of `next_to_pick` | Next highlight (`dimmed`) | R-05, R-22 |
| `rank` | `tuple[int, int]` (`RowDraft.rank`: rank, tiebreak) | best member's priority (§4.10); groups keep the order of their best row. Inside a group, siblings at each level sort startable first: by the best `position` in `LinkIndex.work_order` over the shown rows of their subtree, then by the best priority | default order | R-23 |

A blocker ref into an unconfigured or unshown repo stays a ref: it shows only as the why-line "blocked by #N (owner/repo)" (§4.4); no header tooltip lists such refs.

PR rows (§4.10) are not `LinkIndex` members. `groups.append_pr_group` puts them into one label-only group `Pull requests without issue` (`PR_GROUP_KEY = ("", -1)`, no issue has number -1) after the issue groups, ordered by `priority`; with the Pinned & starred group on, its lift then moves starred PR rows out of it. Under a column sort the group stays last.

### 4.10 Row view (`RowView`)

A row is an issue, or an open PR that no issue row shows (R-43). Issue rows are built by `assess_row()` from `RowFacts` + `AssessContext`; PR rows by `pr_rows.build_pr_rows` from the `OPEN_PRS` global fact (§4.6), already finished. The highlight and render stages set `dimmed` and the render fields at publish time; memory only.

**PR rows.** `kind == "pr"`, key `(repo full name, PR number)` in the registry's canonical spelling (`RepoRegistry.canonical_key`); PRs and issues share one number sequence per repo, so a PR key never equals an issue key. Filled: Repo, `#` (the PR number), Title, `url` (the PR), PR (`#n · flags`, the same `health_flags` as issue rows, §4.6), Assigned to (the PR's assignees), Author (`PR_AUTHOR` cell, `me` for the current user), Turn (`TURN_CELL`: 👤 when I am the author or a requested reviewer, 👥 for `waiting for @<author>`, else empty); empty: Status, Blocked by, Session, Jenkins, Tasks. `selected_by`: `unlinked_prs` (picked by `prs.unlinked`, §4.12) and/or `starred`. `context=False`, `dimmed=False` in every view mode, `status`, `category` `None`, `held=False`, `next_to_pick=False`. Next action, first match: `resolve conflict` → `fix CI` → `merge` (`merge_ready`) → `review` (author is not me and the PR is not approved) → `waiting for @<author>`; `priority = (that rank 0–4, PR number)`. Attention: dark red for an untrusted PR author or untrusted feedback; red for a merge conflict, failing CI, final code-scanning alerts or trusted review feedback (`automated_problems(health) + review_problems(health)`, the issue rows' problem lists), reason `PR #N: <problems> — no issue, so no bot fixes it` (no coordinator acts on a PR without an issue); behind base gives no tint; drafts follow the same rules; the highest level wins. Issue-row rules are unchanged. Trusted feedback of a PR row: unresolved threads, standing changes-requested reviews and trusted conversation comments newer than the PR's handled watermark (`prs.comments_handled`, §4.12; none stored = every one counts), never by the PR author or a `[bot]` login; untrusted conversation comments are ignored, untrusted threads and reviews go to `untrusted_feedback`. The watermark filters the comments only. Row menu **Mark comments handled** (every PR row) stores it; the next `pr_health` run re-assesses the PR, since its health no longer carries the stored watermark. Merge stays disabled while trusted feedback counts (`merge_ready`). `why`: the PR-health error, if any. Issue-only actions (open issue, refresh issue, history) do not apply to PR rows.

| Field | Type | Derivation | Shown as | Req |
|---|---|---|---|---|
| `kind` | `Literal["issue", "pr"]`, default `"issue"` | `"pr"` for rows built by `build_pr_rows` | the grouper sees only issue rows; PR rows go to the Pull requests without issue group (§4.9) | R-43 |
| `key`, `repo_name`, `title`, `url` | §4.1–4.2 | copied (PR rows: from the PR) | Issue, Repo, Title | R-10 |
| `selected_by` | `tuple[str, ...]` | names of the row selectors that picked the row | Next Action tooltip "listed because …" | R-15 |
| `context` | `bool` | not picked by the `active` selector (Groups / All scope, pinned / starred only, or `extra_labels` only) | no next action; dimmed under highlight Active; kept rows (closed, picked only by `kept_merged`) are greyed in every mode, `Attention.NONE` and ranked last | R-05, R-13, R-100, R-111 |
| `status` | `StatusInfo \| None` | §4.3 | Status column | R-11 |
| `category`, `assignment` | §4.3, §4.2 | — | Show bot / human / unassigned; Show unassigned exempts rows with `attention >= RED` | R-02, R-03 |
| `attention` | `Attention` NONE / YELLOW / RED / DARK_RED | max over contributors: label `attention`, PR code rules (F3), anomalies (2+ or unknown status labels, 2+ sessions), mismatch (F2), quiet build log (§4.7), nobody assigned at a session-eligible human step (`unowned`, order 170; an unassigned `status-11q` row too, also when held only by open blockers, with its own reason `nobody assigned — answer or approve on GitHub`) | row tint | R-45..R-47 |
| `attention_reasons` | `tuple[str, ...]` | one line per emitted level | tooltip, the Next Action "!" hover, Details… | R-15 |
| `held`, `hold_reasons` | §4.4 | — | marker, tooltip | R-20, R-21 |
| `next_action`, `why` | `str`, `tuple[str, ...]` | the `next_action` contributor (order 330, after `interactive_session` 310 and `awaiting_blocker` 320) picks the first matching text from the `SESSION_CELL`, the session assessment, the status label, the hold reasons, the `PR_CELL` (`status-10`, `status-99f`), the status row's kind (`create`, `create_untrusted`, `needs_branch`) and the assignment; it shows no CLI strings (`StatusRow.action`, `ACTION_DISPLAY`). Order: sessions unknown / error → `retrying — see tooltip`; 2+ sessions → `close the extra sessions`; one session → `close the stray VS Code window`; an active session whose issue is closed, merged (`is_merged_issue`) or open but stale / ineligible, with known issue facts → `<what> — close VS Code[; tail]` (`<what>`: `merged` / `closed` / `status moved on`; tail `; folder kept (local work)` when dirty, `; folder is then removed` when Launch interactive is on and the folder is clean or empty, else none, plus the why-line "Launch interactive is off — remove the folder by right-click after closing VS Code" when it is off); an open, stale / ineligible issue whose status is a failure status (`StatusInfo.failure`) reads instead `new problem — close VS Code for a new session, or type /check_branch_status <N> in this one` when closing lets the hub start a new session (stale, Launch interactive on, folder clean or empty, no open native blocker, issue not in `LAUNCH_PREVIEW`'s `needs_branch`; a missing `LAUNCH_PREVIEW` counts as not missing), else `new problem — type /check_branch_status <N> in the session` (same command for every failure status; 👤; no extra attention, the failure status colours the row; why-line equal to the text, no Launch-interactive-off why-line; an unassigned or ignore-labelled issue is never stale, so it keeps `continue in VS Code`); else `continue in VS Code`; a gone folder → `nothing to do — removed when Launch interactive is on` (off) / `link a branch` (on, eligible, unblocked, known facts, in `LAUNCH_PREVIEW`'s `needs_branch`; yellow, reason "linked branch missing") / `queued: no free session slot` (on, eligible, unblocked, known facts, listed in the launch preview, all slots taken per `SessionCell.capacity`) / `new session starts shortly` (on, eligible, unblocked, known facts, listed in the launch preview, a free slot) / `nothing to do — removed shortly` (every other case, also without a preview), no attention except `link a branch`; `on hold: blocked by #N`, `double-click Session to reopen` (dirty but reopenable), `commit/push or discard changes` / `push or drop local commits/stash` (dirty, no longer needed; by `dirty_reason`), vscodeclaude `would_delete` (the decision after the 5-minute wait, `decision_after_wait`) with Launch interactive on → `folder removed within ~N min` (N = ⌈(300 − inactive s + one 180 s cycle) / 60⌉), `folder removed after 5 min closed` (no inactive stamp), `folder removed on the next run` (wait over); off and not reopenable → `remove folder (right-click)`; a closed, reopenable session of an open, stale issue with known facts and Launch interactive on, which the cycle cannot replace → `old session blocks a new one — close all VS Code windows` (`decision_after_wait` holds the delete back with the `NO_WINDOW` reason: VS Code still holds the folder; why-line equal to the text, yellow reason "old session blocks a new one") / `session skipped: <reason>` (git `Error` / `No Git` on a non-empty folder; yellow), both 👤; `reopens automatically` / `double-click Session to reopen`, `session skipped: <reason>`, `session: <reason>`; no session → `fix status labels` / `no status label — add status-01` (open issue without any status label; yellow through the `status` contributor's `no status label` reason), `status-11q` (`ISSUE_YOUR_TURN_ID`; no session commands) not held or held only by open blockers → `your turn: answer or approve` (assigned to me or to nobody) / `waiting for @x` (assigned only to others), `on hold: blocked by #N[, #M]` / `on hold: label <name>` (`status-01b` adds the why-line "re-analysis once it closes"), `status-10` (from the `PR_CELL`'s `escalation_target` and `bot_on`): `bot will resolve merge conflict` / `bot will fix failing CI` (Launch bot on), `resolve merge conflict — Launch bot is off` / `fix failing CI — Launch bot is off` (why-line: Launch bot off, "the scheduled job may escalate to <label>"), `review follow-up needed` (`pr_review_comments`, Launch bot on or off), `behind base — update branch` (`mergeable_state` `behind`, no escalation target; red, reason "PR #N: behind base"), `ready to merge` (`merge_ready`), `waiting for merge` (why-line: "no open PR", "PR not checked yet" (no `PR` fact yet, or a parent issue `pr_health` never assesses), "CI running", "GitHub is still computing mergeability", "PR is a draft" or "PR not merge-ready (mergeable state: <state>)"), `status-99f`: `ready to merge` when the `PR_CELL` is `merge_ready` (why-line "last merge failed; the PR is merge-ready now"; attention stays dark red), else it falls through to the texts below, `merged` (`status-99`), `bot: <step> running`, `bot: queued` (why-line: Launch bot off, or "waits for the Launch bot"), `waiting for merge` (status needs no session), `link a branch`, `your turn: review only (untrusted body)`, `your turn: <step> — session starts` / `queued: no free session slot` / `your turn: <step>` (Launch interactive on / queued / off), `assign to a human`, `your turn: <step>` (`your turn` without a step), `waiting for @x`. The on / off variants read `SessionCell.launch_interactive`. Where windows can't be checked (`signals.windows_uncheckable`), a session row reads as with Launch interactive off, since nothing is deleted or restarted; with it on, the why-line is "can't check for an open window — no automatic delete or restart" (closed session) or "can't check for an open window — remove the folder by right-click after closing VS Code" (out-of-date active session), and folder-gone rows are unaffected; `<step>` is `StatusInfo.step`; only the `folder removed …` texts name a time. Turn (`TURN_CELL`), from the same branch as the text: 🤖 `bot: … running`; ⏳ `bot: queued`, `bot will …`, `reopens automatically`, `queued: no free session slot`, `new session starts shortly`; ⏸ `on hold: …`; 👥 `waiting for @x`; ✓ `waiting for merge`, `merged`, `—`, `folder removed …`, `nothing to do — …`; none for `retrying — see tooltip`; 👤 for every other text (`session skipped: …`, `session: …`, `continue in VS Code`, `double-click Session to reopen` and the `close VS Code` texts included). Attention: yellow for retrying, dirty and no longer needed, skipped, old session blocks, `link a branch`, untrusted body; red for the stray window and `behind base — update branch`; dark red for 2+ sessions (`fix status labels` rows are dark red through the `status` contributor); context rows → none. Released `01b` rows without a session (`blocked_by_open == 0`, no ignore label) keep their text from this chain; the `awaiting_blocker` contributor adds a why-line: assigned to me "blocker #N closed — re-analysis" ("blocker released — re-analysis" without refs), unassigned "assign to re-analyse"; `why` adds hold, PR, mismatch, launch-outcome lines, and the `work_order` contributor's (order 165) lines: "M transitively · in a dependency cycle · on critical path" (each part only when it applies; transitive only when M exceeds the direct dependents in the node set) and "merge first: unblocks N" (`pr_created` rows with `blocks_count` N > 0) | Next Action column, tooltip | R-15 |
| `cells` | values under `CellKey[T]` (§3) | per contributor; `WORK_ORDER` (`WorkOrderCell`: the row's `WorkOrder`, direct dependents in the ranked node set and open blockers as short refs) from the `work_order` contributor (order 165) | Jenkins, PR, Tasks, Session, Turn (`TURN_CELL`), Assigned to, Labels (`LABELS`, blank on PR rows) columns; Order column (`#<position>`, blank without one; ascending sort puts positioned rows first; tooltip: blocks / transitive count, critical path, blocked by, cycle) | R-10, R-30, R-40, R-110, R-100, R-111 |
| `priority` | `tuple` sort key | `(rank, tiebreak, updated_at or "", repo order, number)`: `RowDraft.rank` from F5's `priority` contributor (rank 1–5; rank 1 needs an open issue; a `status-11q` row assigned to me is rank 1 although it starts no session, also when held only by open blockers, not with an ignore label; tiebreak in rank 3 is `-blocks_count` from `LinkIndex.work_order`, else `-len(blocking)`; 0 in other ranks) and the `kept_merged` contributor (order 300; kept rows get rank 6 and sort last; a non-context closed row with exactly one live, active session whose folder exists, not the stray-window case, with known issue facts (`has_active_session`) is also ranked last and has its attention reset, without greying or Dismiss), then oldest `updated_at` | default sort | R-23 |
| `stale` | `frozenset[str]` part names | `Fact.error` set, or age > 3 × the source interval | greyed cells | N-01 |
| `next_to_pick` | `bool` | `key in links.next_to_pick` | tooltip "next to pick" | R-22 |
| `dimmed` | `bool` | highlight stage from the view mode (§3): `colours` → `False`; `active` → `context`; `next` → not `next_to_pick`; on top of that, kept rows (`kept_merged`) are greyed in every mode (`colours`, `active`, `next`) | greyed row; nothing else greys a whole row (D-04); `stale` greys cells | R-04, R-05 |
| `busy` | `str \| None` | `RowMemory.busy` | "refreshing…" | R-71, R-42 |
| `render` | `Mapping[str, CellRender]` per column id | render stage (publish time, after the highlight stage): text, colour hex, grey flag, sort key, filter values, link, chip hex from the column specs | table cells (model and delegate look them up) | — |

`render` is excluded from equality (`compare=False`): it is derived from the other fields and the fixed column set.

### 4.11 Snapshot and footer (`HubSnapshot`)

| Field | Type | Source | Req |
|---|---|---|---|
| `issues` | `Mapping[IssueKey, IssueData]` | every cached issue of the shown repos (closed ones: §2) | R-12 |
| `global_facts` | `Mapping[PartKey[Any], Fact[Any]]` | every producer's global parts plus the engine-derived `STATUS_ROWS` (§3) | R-15, R-32 |
| `links` | `LinkIndex` | layer 2a | R-12, R-21 |
| `view_mode` | `ViewMode` | `hub.json` `view_mode` (§3) | R-05 |
| `scope_rows` | `tuple[RowView, ...]` | rows of the view mode's scope before the filter stage; value lists of the column filters (F8) | R-108 |
| `rows` | `tuple[RowView, ...]` | `scope_rows` that pass the Show filters and the column filters (`row_passes`) | R-04, R-10 |
| `groups` | `tuple[GroupNode, ...]` | grouper; the one tree every front-end renders. `GroupNode` is recursive: `children` are `GroupNode`s, a leaf is a node with a row and no children. Each node with children, at any depth, carries `attention` (worst level of its non-context descendant rows) and `attention_lines` (one line per red / dark-red non-context descendant row), set by `groups.with_header_attention` after the Pinned & starred and label-group lifts | R-12, R-105 |
| `repos` | `Mapping[RepoName, RepoState(last_fetched, stale, paused, error)]` | issue cache (`stale` from the age of `last_fetched`, §4.1), registry and `issue_cache` errors (§4.1), engine | R-16 |
| `sources` | `Mapping[str, SourceState(last_ok, last_error, next_due, running, last_started)]` | engine; `last_error` = the error of the latest run (`None` after a successful one); `last_started` = start time of the latest run, set when it starts | N-01 |
| `cycles` | `Mapping[str, CycleState(running, last_run, last_error, paused_until, rate_limited)]` | engine; `rate_limited` = the latest run returned a rate limit with its partial result | N-01 |
| `footer` | `tuple[FooterItem, ...]` | footer segments from the footer parts | R-32, R-109 |
| `taken_at` | `datetime` | engine clock | N-01 |
| `paused_until` | `datetime \| None` | engine: end of the current rate-limit pause; `engine_state` footer segment | N-01 |
| `config_error` | `ConfigProblem(file, line, message) \| None` (`line` is `None` when there is no line to name; `message` shows no file content) | engine: config.toml unreadable (the registry stays empty at start, keeps its previous value on a rebuild); `engine_state` footer segment | N-01 |
| `settings_problem` | `SettingsLoadProblem \| None` | `SettingsStore.load_problem`: hub.json unreadable at start, restored from hub.json.bak or defaults; `settings_notice` footer segment | N-01 |
| `column_filters` | `Mapping[str, tuple[str, ...]]` | `hub.json` `column_filters` (§4.12), registered filterable columns only; filter-icon marks and the `filters_active` footer segment | R-108 |
| `hidden_by_show` | `int` (default `0`) | `filters.count_hidden_by_show(scope_rows, Filters.from_settings(settings))` in `build_snapshot`: scope rows failing a Show button, column filters not counted; kept by `footer_snapshot`; `hidden_by_show` footer segment | R-108 |

`FooterItem` — one footer segment's rendered text:

| Field | Type | Source | Req |
|---|---|---|---|
| `text` | `str` | the segment's renderer | R-32 |
| `tooltip` | `str \| None` | the segment's renderer | R-32 |
| `attention` | `Attention` | the segment's renderer; colours the text | R-32 |
| `id` | `str` | `FooterSegment.id`, copied by `build_snapshot`; the UI updates the item in place by it | R-32 |
| `zone` | `FooterZone = Literal["left", "centre", "right"]` | `FooterSegment.zone`, copied by `build_snapshot`; renderers never set `id` or `zone` | R-32 |
| `action` | `str \| None` | the segment's renderer, else `FooterSegment.action`; registered action id a click runs (`None` = display-only). Only the config error sets it in the renderer (`config_error_dialog`) | R-32 |

Footer segments (`id`, `order`, `zone`): `last_fetch` 10, `engine_state` 20, `settings_notice` 25, `rate_limit` 30, `kept_merged` 32 (`merged: N` over the scope rows, hidden at 0) — left; `sessions` 35, `launch_bot` 40, `executors` 45 (`Jenkins: <busy> busy · queue <n>`, `Jenkins: <busy>/<capacity> busy · queue <n>` with capacity configured; server busy / total in the tooltip) — centre; `cpu` 50, `filters_active` 60, `hidden_by_show` 61 (`N rows hidden by Show`, hidden at 0) — right. Orders are distinct.

Notifications (attention transitions into red / dark red) are not part of `HubSnapshot`: F11's tray extension computes them with `notify.diff` over the non-context `rows` (not `scope_rows`, so what the window lists) of two delivered snapshots, only for keys present in both, and only once the start-up gate is open.

Diagnostics export: Help → Copy diagnostics… renders the last applied snapshot with `build_diagnostics` (`hub/core/diagnostics.py`) as one JSON block after a header line (no Markdown sections). Enums appear by name; issue keys as `owner/repo#N` everywhere (mapping keys and values), part names as mapping keys. Values of sensitive field names (dataclass / NamedTuple fields) and tokens in text are redacted; mapping keys such as repo names are data and never trigger redaction (commit SHAs kept). Global facts carry values only for the whitelisted facts and counts for large ones (`LAUNCH_PREVIEW` and `STATUS_ROWS` values never). Rows are capped at 500 (attention ≥ yellow first); each row carries structured `attention` / `attention_reasons` / `why` / `selected_by` / `hold_reasons` fields, leaves out `None`, empty texts and empty containers, and drops the cells that repeat another field (`status`, `repo`, `issue`, `work_order`). `links` carries `components` (group → member keys), `headers` (group → header key or `null`) and `members`: for every member of a work group holding a shown row, `is_parent` and the raw `parent` / `sub_issues` / `blocked_by` fields (`null` = not fetched; issue bodies never exported). Hidden-row counts are split by Show / column filters; `stalls` holds the count and longest duration (`max_ms`) of the `UI stalled` records in the exported tail; the log tail holds the last 200 lines.

### 4.12 Hub settings (`hub.json`)

Written only by `SettingsStore` (H1a); one owner per top-level key; unknown keys survive a save.

An unreadable `hub.json` (not a JSON object, zero bytes, NUL bytes) → the settings are loaded from `hub.json.bak` if that is readable, else from defaults. Either case is recorded as `SettingsStore.load_problem` (`SettingsLoadProblem`, kind `restored` / `defaults`), shows the `settings_notice` footer item until the next restart and logs one WARNING after start. Nothing is written at load; the next save rewrites `hub.json`. A missing `hub.json` means a fresh install: defaults, no notice, even with a `.bak` present.

| Key | Type | Owner | Default | Req |
|---|---|---|---|---|
| `repos.<name>` | `{show, interactive, bot: bool}` | H1a (entries F1, F4) | `{true, true, true}` | R-60, D-28 |
| `launch` | `{interactive, bot: bool}` | H1a (entries F1, F4) | `{false, false}` | R-61 |
| `view_mode` | `str`, a `ViewMode.id` | H1a (modes F5 too) | `active`; unknown id → `active` | R-05 |
| `filters` | `{show_bot, show_human, show_unassigned, show_favourites: bool}` | H1a (`show_favourites` F11) | `{true, true, true, true}`; `show_favourites` is the Pinned & starred group switch (View menu), the others are the Show buttons | R-02, R-03, R-100 |
| `column_filters` | `{<column id>: list[str]}` excluded values | F8 | `{}` | R-108 |
| `table`, `window` | sort, widths, visible columns; geometry | H1b | `ColumnSpec.default_visible` | R-14 |
| `collapsed` | sorted `list` of `[repo, number]`: tree nodes the user collapsed; key = the top-level node's header issue, else the node key (sentinels for Pinned & starred, Label: X, Pull requests without issue); validated on load (`load_collapsed`); a key still carried by a node with children in the tree is never pruned (a collapsed closed-epic group stays collapsed); any other issue entry is pruned when its repo has scope rows, is fetched and error-free and the issue is closed or missing; cleared by View → Reset layout | hub UI (#1854) | absent = none collapsed | R-10 |
| `tray` | `{close_to_tray: bool}` | F11 | `{true}` | R-105 |
| `repo_extras.<name>.chore_label` | `str` per repo; empty = default | F12 | `chores` | R-102 |
| `log` | `{level}` | F6 | `INFO` | R-82 |
| `ui` | `{theme: "system" \| "light" \| "dark"}` | hub UI (#1732) | `system`; unknown value → `system` | — |
| `favourites.local` | `list[str]` of `owner/repo#N`, this machine's starred issues and PRs; cleaned on every read and write; written by `HubEngine.set_local_favourite`, pruned after a full publish (an entry goes only when it is no open issue and its repo's fetched open-PR list lacks it) | F11 | `[]` | R-100 |
| `prs.unlinked` | `mine` / `all` / `none`: which open PRs without an issue row get a row; mine = author, assignee or requested reviewer is me (`me` unknown → none) | #1726 | `all`; an invalid value → `all` | R-43 |
| `prs.comments_handled` | `dict[str, str]`: casefolded `owner/repo#N` → UTC ISO time (seconds, the form of GitHub's `created_at`), the handled watermark of a PR without an issue; cleaned on every read (`clean_comments_handled`); written by the Mark comments handled UI handler; read by `pr_health` (`assess_open_pr(handled_at=…)`); pruned after a full publish when the repo's fetched open-PR list lacks the PR | #1920 | `{}` | R-41, R-43 |
| `view.extra_labels` | `list[str]` label names chosen under View → Label groups…; cleaned by `clean_extra_labels` (strings only, casefolded dedupe, order kept); written by `HubEngine.set_extra_labels` | #1813 | `[]` | R-111 |

The pinned label (R-100) is not a `hub.json` key: it is a `labels.json` `hub_labels` entry (`"pinned": true`, default label `pinned`).

### 4.13 Issue timeline (`IssueTimeline`, F10)

Fetched only when the History dialog opens (R-52), never part of `HubSnapshot` and never cached. Lives in `mcp_coder.services.issue_timeline` (Qt-free, hub-free): `load_timeline(repo_name, repo_url, executor_job_path, number, paused_until, now) -> IssueTimeline` fetches the GitHub part (events, then comments), the PR part (`query_issue_prs`, the issue's closing PRs; skipped with the GitHub part's reason when paused, rate-limited or without an `IssueManager`) and the Jenkins part, each of the four failing on its own with its reason; `build_timeline(changes, builds, now, *, comments=(), prs=()) -> tuple[TimelineRow, ...]` is pure. Times are aware UTC; events without a parseable time are skipped.

- `TimelineRow = Period | StateChange | PrEvent | BuildEntry | CommentEntry`. `StateChange(at, event, actor)` is only the "closed" row; `PrEvent(at, kind, ref, author, url, role)` is a closing PR's `opened` / `merged` / `closed` row (always top level, no duration); `BuildEntry(BuildInfo, step, comments)` at top level is a build outside every `bot_busy` period; `CommentEntry(at, author, body, url, trusted, failure)` at top level is a comment outside every build and period.
- `Period`: `start`, `label` (`None` after a one-sided removal), `from_label`, `role` (`coordinator` / `bot` / `human`), `actor`, `duration` (`None` for a change while closed or a one-sided removal), `current` (runs until `now`), `reopened`, `builds` (the period's builds by start), `bot_build` (for a bot transition, the newest build of the busy period it ends), `comments` (the period's comments not placed under a build).
- `BuildEntry.comments`: the comments whose Build URL names this build.
- `CommentEntry`: `at` (`None` when `created_at` is missing or unparseable), `author`, `body`, `url`, `trusted`, `failure` (the parsed workflow failure / hand-off / crash comment, `None` otherwise).
- `IssueTimeline`: `rows`, `now`, `github_error`, `jenkins_error`, `jenkins_note` (which builds were searched and which were not loaded), `comments_error`, `pr_error` (`PR lookup failed`, or the GitHub part's reason when the lookup was skipped).

Build range: page 1 is the newest 100 builds of the executor job (`get_builds_overview`); when the issue's start (the first status change) is known, page 1 is full and its oldest build started after the start, a second request `get_job_builds(job, 100, 1000)` loads the builds after it, so at most the newest 1000 builds are searched. Page-2 builds already on page 1 (same job and number) are dropped. `jenkins_note` reads `searched the newest N builds of <job>` (N distinct builds), plus `; builds before YYYY-MM-DD HH:MM not loaded` (local time of the oldest loaded build) when page 2 is full and still newer than the start, `; older builds not loaded (Jenkins timed out); rerun` on a timeout, or `; older builds not loaded: <error>` on another failure. A failing second request goes into `jenkins_note`, not `jenkins_error`, so page 1 stays shown.

Rules: a status change while open ends the running period and starts the next; a close ends it and is a row of its own; a change while closed is a period without duration; a reopen is a period with the last known label that restarts the clock; the last running period lasts until `now` and is shown "as of HH:MM". Phase is the label's `category` in `labels.json` (`bot_pickup`, `bot_busy`, `human_action`; anything else "—"). The role comes from the transition, not the actor: `bot_pickup → bot_busy` is coordinator, any transition out of `bot_busy` is bot, everything else (including reopen) is human. A build attaches to the `bot_busy` period whose window `[start − BUILD_START_TOLERANCE, end)` contains its start; among several, the period labelled `BUSY_OF_STEP[step]` wins, then the latest-starting one. Builds are matched by config section name plus issue number (`parse_build`), so two sections pointing to the same repo don't share builds. A PR row's role is bot when its time lies in a `bot_busy` period, `start <= at <= end`, else human (never from the PR author: the workflow opens PRs with the user's token). At equal times a period or close sorts before a PR row, a PR row before a build, a build before a comment; rows without a time come last.

Comment rules: trust comes from `is_trusted_author` with `get_trusted_commenters()`, called once per load and stored on each `CommentEntry`. Only a trusted author's body is parsed (`parse_failure_comment`, `workflow_utils/failure_handling.py`, the inverse of `build_failure_comment`). A parsed comment goes under the loaded build matching `(job_path, number)` from its Build URL (host ignored); the build match wins over time. Otherwise a comment goes under the period whose `[start, start + duration)` contains its time (the current period ends at `now`), else to top level, as is a comment after `now`; a comment without a time sorts last. A rate limit on the events request skips the comments request with the same reason.

**Build phases (`BuildPhases`).** Loaded only when a History build row's "Build timeline…" entry is clicked (R-52), never part of `HubSnapshot`. `load_build_phases(job_path, number, now) -> BuildPhases` in `services/issue_timeline/build_phases.py` (Qt-free, hub-free); `HubEngine.load_build_phases(job_path, number) -> Future[BuildPhases]` runs it on the long action pool (`ActionRunner.submit_long`, `hub-action-long`); while the engine stops, the future already carries the `RuntimeError`. The phase-line parser and the timeline maths (`phase_spans`, `phase_rows`, `select_phases`, `pipeline_gaps`, `console_offset`) live in `jenkins_operations/phase_timeline.py`, shared with `tools/workflow_timing`. The LLM part comes from `services/issue_timeline/build_llm.py` (`load_llm_part`, `llm_intervals`, `place`), which reads the hub user's MLflow store through the read-only `llm/mlflow_reader.py` (raw `sqlite3` with `mode=ro`, never `mlflow`; `find_build_runs` matches `ci.job_name` / `ci.build_number` tags of active runs and returns a typed `StoreProblem(kind, message)` instead of raising). It is loaded on every path, also when the phase part failed, and fails on its own into `llm_error`.

- `BuildPhases`: `build` (`BuildInfo`), `now` (load time; the end of a running build), `rows` (sorted by start, longer first on ties, an LLM step after a phase starting at the same time; each LLM step followed by its tool calls; steps without times last), `source` (`N mcp_coder log file(s)` / `console`; `None` when the phase part failed), `outside_total` (every hole between phases, also those below `MIN_GAP_S` = 20 s that get no row; without LLM time when the LLM part loaded), `notes` (no-phase-lines notice, time-zone note), `phases_error`, `llm_error` (why the LLM part is greyed: not configured, not SQLite, DB missing / locked / unreadable, no runs with the store path, unreadable artifacts with the artifact URI), `llm_store` (the MLflow DB path or tracking URI read; `None` when not configured), `llm_loaded` (property: `llm_store` set and no `llm_error`; `build_llm.is_loaded`).
- `PhaseTimelineRow`: `kind` (`phase` / `pipeline` / `outside` / `llm` / `tool`), `name` (an LLM step reads `LLM <step_name> workflow=<workflow>`, a tool call its tool name), `start`, `end` (aware UTC; `None` for a tool call without `ts` or a step logged without times), `depth` (phases containing it; an LLM step one deeper than the innermost phase containing its start, else 0; a tool call one deeper than its step), `status` (`ok` / `error` / `exit` / `unfinished` for phases; the logged status for LLM steps, `no end time` for an open step), `step`, `self_time` (phase time minus contained phases, and minus LLM time when the LLM part loaded; phases only). The hole label reads `outside phases and LLM` when the LLM part loaded, else `outside phases`.

LLM rules: an open step (start, no end) ends at its run's end when that is after its start, else at the build's end (now while it runs). Steps without `started_at` add no LLM interval. When any run's artifact folder cannot be read, the whole LLM part is greyed with that run's artifact URI.

Source order: the build's archived `mcp_coder_*.jsonl` artifacts, each file paired on its own, then combined (`select_phases`); else the console through the on-disk `LogCache` (a running build is fetched fresh). Artifacts are not cached. Console asctimes are naive executor-local times: they are corrected with `console_offset` (the executor's UTC offset from a line with both the Timestamper ISO `Z` prefix and the asctime, rounded to 15 min); without a Timestamper prefix the hub's local zone is used and a note says so. Errors: `get_build` failing raises (nothing to show); every later failure (artifact list, download, console, malformed phase line) becomes `phases_error`.

### 4.14 Dependency chart (`ChartPayload`)

Computed on demand (R-53) by `chart_payload(snapshot, anchors, catalogue, titles=None)` (`hub/core/dependency_chart.py`), never part of `HubSnapshot`; the payload is never cached, but the titles of closed sub-issues live in the process-lifetime map `DONE_TITLES` (filled by the chart action, read by `chart_payload`). The first open anchor (closed anchors skipped) decides the group; fewer than two ranked nodes → `None`, no fall-through to a later anchor. Nodes and edges come from `work_graph` (`hub/core/links_work_order.py`), the same as `build_work_order`, so the chart ranks what the Order column ranks. `rank_work` runs forward (path, critical path, cycles, blocks count) and on the reversed edges (its `path` is the step); `top = max(step + path − 1)`, slack = top − (step + path − 1). Summary spans come from `nest_group` (`hub/core/nesting.py`).

Row order: the main view's. `GROUPER.group(...)` (`hub/core/groups.py`) runs on only this group's issue rows from `snapshot.rows`, in their order; the one node it yields is the group's main-view node before `lift_favourites` / `lift_label_groups`, flattened pre-order (a label-only node stands for its issue, the top node for the group's header). Members not shown in the main view go after their `nest_group` parent's subtree; without a parent after the header's subtree at depth 1, without a header at the end at depth 0. Done items go after their epic's open subtree, ordered by number.

Done items: closed children (`links.epics[epic]`) of the group's open epics whose `sub_issues` is not `None`. Title: the cached issue's, else `titles` (the chart action passes `DONE_TITLES`), else `""` (shown as `#N`). `DONE_TITLES` is filled by the chart action with one `list_sub_issues` call per open epic on the action pool (none while `snapshot.paused_until` is set); the worker merges with one `dict.update`, readers only call `.get`.

- `ChartItem`: `key`, `ref` (short ref relative to the group's repo), `title`, `url`, `status` (the main view's Status text: `04:plan-review`, `?`, ignore-status label name), `depth`, `is_parent`, `step` / `last_step` (node: its step; parent: its span; 0: no bar), `path`, `slack` (nodes only), `on_critical_path`, `in_cycle`, `blocks_count`, `outside` (blockers outside the group, count-only line), `status_chip` (`#rrggbb` of the Status chip, `None` without one), `state` (`done` / `error` / `attention` / `waiting` / `progress` / `other`; precedence in that order), `reason` (short bar text: the first attention reason for `error` / `attention`, `waiting for #N`, `your turn`, else `""`), `progress` (`(d/t)` for a parent with epic progress, else `""`), `done` (a closed sub-issue; no steps, slack or critical path).
- `ChartEdge`: `blocker`, `blocked`, `dashed` (an end is a parent; no effect on steps).
- `ChartPayload`: `anchor`, `group`, `members` (done items excluded), `items` (main view order), `edges` (drawable; cycle edges left out), `cycles` (`cycle: #1 ↔ #2` / `cycle: #1 → #2`), `unplaced` (`#a blocks #b` for an edge with an end without a bar), `steps` (= top).

Refresh: an open chart recomputes the payload per delivered snapshot on the UI thread, never through the engine (every action's finish publishes a snapshot), and repaints only when the payload differs. The first open anchor decides; its group dropping below two ranked nodes ends the refresh ("group no longer open").

## 5. Rules

### 5.1 Writers

GitHub is the arbiter for issue facts; there are several writers by nature. **The hub writes shared stores only through their owning functions (mcp-workspace, vscodeclaude, `SettingsStore`), never as raw JSON.**

| Store | Writers | Hub-side path | Conflict handling |
|---|---|---|---|
| Status label on GitHub | humans, skills (also patch the cache through mcp-workspace `set_issue_status`, verified), Jenkins workflows, coordinator dispatch, PR-health escalation, G6 gate, F9 merge | F4 cycle (dispatch, escalation, G6 gate), F9 action | GitHub first, then the cache patch (§5.2). |
| Issue cache files | hub `issue_cache` source, quick refresh (F2, F7), label patches, F4 Launch bot cycle (coordinator label patches), CLI, Jenkins jobs | mcp-workspace functions only | MW2 lock + reload-merge-save (W-2). |
| PR, branch caches | hub `pr_health` source, coordinator `check_pr_health` | `PullRequestCache` / `BranchLookupCache` `save()` | newer snapshot wins; expired slots dropped (verified). |
| Sessions file | F1's cycle, F1's `delete_session_folder` and `open_session` (through G2) | vscodeclaude functions | a process-local `SESSIONS_LOCK` serialises the hub's writers; no lock across processes (G-14): the single-instance hub is the only writer. |
| Log cache | G5 helper (hub, Jenkins watch) | G5 | finished builds only; never rewritten. |
| Repo alerts cache files (`coordinator_cache/<host>_<owner>_<repo>.alerts.json`) | hub `repo_alerts` source, CLI coordinator `log_repo_alerts` | mcp-workspace `get_repo_alerts` only | whole entry written under the cache lock; a busy lock skips the write; errors store nothing. |
| `coordinator_repo_alerts.json` (app data) | CLI coordinator `log_repo_alerts` (last alerts signature per `owner/repo`) | none: the hub never reads or writes it (Launch bot runs without `check_repo_alerts`) | writes serialized by the dispatch lock; a missing or invalid file reads as empty. |
| `coordinator_budget.json` (app data) | CLI coordinator `--all` (start time, `core` / `graphql` records, `paused_until`) | none: the hub never reads or writes it (the Launch bot neither skips nor saves) | last writer wins; written after the dispatch lock is released; a missing, invalid or impossible file reads as absent (normal run). |
| `hub.json` | hub | `SettingsStore` | durable write (temp file + fsync + `os.replace`); the last readable `hub.json` is kept as `hub.json.bak`, an unreadable one is copied to `hub.json.corrupt-<YYYYmmdd-HHMMSS>`. |
| `labels.json`, `config.toml` | release / human | none | read-only for the hub. |

### 5.2 Label writes by hub actions

1. Write on GitHub (`update_workflow_label` / `apply_final_label`).
2. On success, patch the cache: `update_issue_labels_in_cache(repo_identifier, number, old, new)` (one swap; verified; never raises). The patch touches only `labels`, so PR slot fingerprints stay valid.
3. Set the issue's `RowMemory.refreshed_at` (clears F2's `pending_label` overlay), re-read the cache files (no GitHub call) and publish (R-72).

**Launch bot cycle** (F4): steps 1 and 2 happen inside the coordinator. The hub doesn't re-read the cache; it builds replacement `IssueData` from the dispatch records: `STARTED` / `NOT_STARTED` → the label's `next_label`, park → the blocked target; none for `STARTED_LABEL_NOT_UPDATED`. The coordinator skips an issue whose step already has a running build in its executor job, so such an issue produces no dispatch record. `fetched_at` is the repo's `last_fetched`, so the next `issue_cache` poll still wins. `NOT_STARTED`: the coordinator patches the cache to `next_label` although no job started, so the issue stays there until a full refresh and isn't retried meanwhile — existing coordinator behaviour, mirrored by the hub.

**Started builds** (#1725): the `build_refresh` source re-reads (`refresh_issue_in_cache`) an issue once a new queued or running build of a step appears in `STARTED_BUILDS` and the cached labels lack the step's busy label; up to 3 retries on the next `jenkins` polls while the issue holds the dispatch label or no status label. Skipped while the Launch bot cycle runs — its own dispatch is already patched in.

### 5.3 Unknown vs. empty

| Field | Unknown | Empty / no | Rule |
|---|---|---|---|
| any part | `Fact.error` set | `Fact.value is None`, no error | greyed cell vs. empty cell; `get()` → `None` = not applicable (§3) |
| `blocked_by_open` | `None` | `0` | hold counts `None` as 0 (verified); tooltip "dependencies unknown" |
| `blocked_by`, `sub_issues` | `None` (not fetched) | `[]` | show counts only while `None` |
| `sub_issues_total` | `None` | `0` | progress only when > 0 (D-20) |
| `approved` | `None` until MW3 W-6 | `False` | no "approved" state while `None` |
| `mergeable_state` | `None` / `"unknown"` | — | no conflict flag; `unknown`: re-assess in 20 s, 3 times, then every 2 min (`UNKNOWN_RECHECK`, `UNKNOWN_RETRIES`; the source's `wake_at()` runs it early); `None`: re-assess in 2 min |
| `alerts` | `final == False` | `final` and `alerts == []` | flag only when final |
| PR / branch | `PrHealth.lookup_error` (G3; incl. `"ci"` when the branch-CI lookup raises) | no PR, or `branch_status` `not_found` / `ambiguous` | greyed PR cell vs. empty cell — with a why line when `branch_status` is `not_found` / `ambiguous` and the status is in the PR range, without one otherwise |
| sessions | sessions file unreadable → `Fact.error` (strict loader, G2) | `()` | a failed read never turns rows into "session starts" texts (`retrying — see tooltip`) |
| session issue facts | issue that can't be loaded → `IssueFacts` unknown, on every path (CLI and hub): no or empty cache, failed or empty single fetch, empty issue (`number` 0), state other than `open` / `closed`. A single fetch happens only with `fetch_missing=True` and a non-empty cache; a found issue is merged into the cache | — | `decide` never restarts or deletes on unknown facts (G2) |
| `rate_limit` | `{}` before any call | — | footer "unknown" (F14) |
| `status_first_seen_at` | — | — | set to hub start for labels present at start, so a busy label gets the 3 min grace at start-up (no false dark red) |

### 5.4 Timestamps

All times timezone-aware UTC in the core; `IssueData` ISO strings parsed with `parse_iso_timestamp`. Each `Fact.fetched_at` is the source's own observation time: the issue cache's `last_checked` for issue facts (another process's poll counts), the poll time of the assessment for PR facts, the poll time for Jenkins and sessions. A cell greys when `Fact.error` is set or its age exceeds 3 × the source interval.

### 5.5 Never in the issue cache

The cache is shared with the CLI and Jenkins jobs and holds GitHub facts only. Never added to `IssueData` or the cache file: attention, holds, groups, inverted `blocking`, PR health, builds, log labels, session state, task counts, row memory, priorities, filter state.

### 5.6 `hub.json` holds settings, never facts

No fetched or derived data, no poll timestamps, no notification state, no session state. A deleted `hub.json` loses preferences only. Label **definitions** (pinned, epic, attention) belong in `labels.json`; per-user **choices** in `hub.json`.

## 6. Open gaps and owners

| ID | Gap | Owner / resolution |
|---|---|---|
| G-1 | A build waiting for an agent has no display name, so its issue was unknown. | G5 reads the `LABEL` build parameter in the same tree query (§4.7); waiting builds show per row. G5's analysis confirms the parameter is present before agent allocation; if not, waiting builds show only in the footer. |
| G-9 | "No PR" and "PR lookup failed" are indistinguishable today (`lookup_branch` returns `None` for both, verified). | G3: `PrHealth.lookup_error` and `branch_status`. |
| G-10 | `build_assessments` fetched a session issue missing from a non-empty cache individually (GitHub call), and gave every session the all-clear `IssueFacts` default (eligible) when the cache was empty or missing. | Resolved: an issue that can't be loaded gives unknown facts, a third state, on every path (CLI and hub): no or empty cache, failed or empty single fetch, empty issue, unknown state. `decide` returns `SKIP` ("issue facts unknown") and never restarts or deletes on them. The single fetch happens only with `fetch_missing=True` (CLI) and a non-empty cache; a found issue is merged into the caller's cache, existing entries win. The hub passes `fetch_missing=False`. |
| G-11 | `blocked_by_open = None` counts as not blocked (verified). | Kept (matches the bots); tooltip "dependencies unknown" (F5). |
| G-14 | Sessions file has no lock across processes; the store can hold 2 sessions per issue (verified). | No lock added (existing writes stay as they are); the single-instance hub is the only writer; duplicates show as a dark red reason (H1a). |
| G-15 | config.toml is read at start only. | H1a: repo registry rebuilt on file mtime change at an issue poll (H1b's Open config needs nothing more). |

## 7. Naming

| Word | Meanings today | Hub usage |
|---|---|---|
| status | `status-*` label; `VSCodeClaudeSession.status` (label at launch); `BuildInfo.status`; `SourceState`, `RepoState` | `status` = resolved status label; `launch_label`; `build_status`; `*State` for engine bookkeeping |
| blocked / held | label `blocked`; `blocked_by` links; `IssueState.is_blocked` (ignore label only); `SessionAction.HOLD` (native blocker) | `held` = any hold reason; `blocked_by` only for links; never `is_blocked` in hub code |
| stale | `RowView.stale` (fact age); `IssueState.is_stale` (label moved since launch); `stale_timeout_minutes` (label age, `gh-tool define-labels` only) | `stale` only for fact age; "stuck" for F2's M1 (D-05) |
| epic | `epic: true` label flag; any issue with sub-issues; group kind | `epic_label`, `is_parent`, `GroupKind.EPIC` |
| repo | section name; `owner/repo` | `repo_name` vs. `repo_full_name` |
| IssueFacts | vscodeclaude assessment input | the hub never names a type `IssueFacts` |
| refresh | full / incremental cache refresh; `refresh_issue_in_cache`; `ActionResult.refresh` | "quick refresh" for one issue |
