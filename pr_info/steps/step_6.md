# Step 6 — `sessions` source, detection lock, warn-once filter, `active` / `all_open` selectors, `status` / `next_action` contributors

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_6.md`), plus issue #1569's "`sessions`", "Detection lock", "`active` row selector", "`all_open` row selector", "`status` contributor", "`next_action` contributor" bullets and the Constraints "Repeated warnings" and "Sessions source and rate limits". Steps 1–5 are merged. Implement step 6 only, test first; G2 functions are monkeypatched in unit tests (no window enumeration, no git, no GitHub). In this same step, add `vulture_whitelist.py` entries for every field and protocol slot added here but not yet used. Run pylint, pytest (fast unit run), mypy, lint-imports and vulture; format; one commit.

## Precondition

`mcp_coder.workflows.vscodeclaude.assessment.build_assessments` must accept the keywords `fetch_missing` and `decision_log_level`, and `mcp_coder.workflows.vscodeclaude.status.status_rows` must accept `repo_filter` as a keyword. If not, write one line naming the function to `pr_info/.blocked.txt` and stop.

## WHERE

- New: `src/mcp_coder/hub/core/detection_lock.py`, `warn_once.py`, `rows/basic.py`, `assess/status.py`, `assess/next_action.py`
- Extend: `sources/sessions.py` (`SessionsSource`), `sources/__init__.py`, `rows/__init__.py`, `assess/__init__.py`, `engine.py` (install / remove the warn-once filter)
- Tests (under `tests/hub/core/`, mirroring the source tree): `sources/test_sessions.py`, `test_warn_once.py`, `rows/test_basic.py`, `assess/test_status.py`, `assess/test_next_action.py`, `test_engine_sessions.py`

## WHAT

```python
# detection_lock.py
DETECTION_LOCK = threading.Lock()   # around the hub's calls into G2 assessment / detection; F1's launch cycle imports it

# warn_once.py
SESSION_PATH_LOGGERS: tuple[str, ...] = (
    "mcp_coder.workflows.vscodeclaude.status", "mcp_coder.workflows.vscodeclaude.helpers",
    "mcp_coder.workflows.vscodeclaude.detection", "mcp_coder.workflows.vscodeclaude.assessment",
    "mcp_coder.workflows.vscodeclaude.issues", "mcp_coder.workflows.vscodeclaude.cycle")
class WarnOnceFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool     # WARNING+ passes once per (logger name, rendered message)
def install(names: Sequence[str] = SESSION_PATH_LOGGERS) -> WarnOnceFilter
def remove(filt: WarnOnceFilter, names: Sequence[str] = SESSION_PATH_LOGGERS) -> None

# sources/sessions.py
class SessionsSource:
    name = "sessions"; cost: Literal["local"] = "local"; interval = timedelta(seconds=10); after = ("issue_cache",)
    def enabled(self, settings: Settings) -> bool            # True
    def poll(self, ctx: PollContext) -> SourceResult

# rows/basic.py
def is_active_status(labels: Sequence[str], catalogue: LabelCatalogue) -> bool
def select_active(issues, facts, selected, ctx) -> set[IssueKey]
def select_all_open(issues, facts, selected, ctx) -> set[IssueKey]
ACTIVE_SELECTOR = RowSelector("active", 100, frozenset({"active", "all"}), select_active)
ALL_OPEN_SELECTOR = RowSelector("all_open", 200, frozenset({"all"}), select_all_open)

# assess/status.py
class StatusContributor: name = "status"; order = 100; def contribute(self, facts, ctx, draft) -> None
# assess/next_action.py
class NextActionContributor: name = "next_action"; order = 300; def contribute(self, facts, ctx, draft) -> None
```

Registries: `SOURCES = [IssueCacheSource(), SessionsSource()]`, `ROW_SELECTORS = [ACTIVE_SELECTOR, ALL_OPEN_SELECTOR]`, `CONTRIBUTORS = [StatusContributor(), NextActionContributor()]`.

## HOW

- Imports: `load_sessions_strict` (`…vscodeclaude.sessions`), `load_vscodeclaude_config` (`…vscodeclaude.config`), `build_assessments` (`…vscodeclaude.assessment`), `load_to_be_deleted` (`…vscodeclaude.helpers`), `status_labels` (`mcp_coder.jenkins_operations.console_log`) — reused, not reimplemented.
- The sessions source is read-only: never `apply_assessments`, never writes the sessions file.
- `HubEngine.start()` calls `warn_once.install()`; `stop()` calls `warn_once.remove(...)`. A logger-level filter only sees records created by that logger, so it is installed on each module logger by name; `test_warn_once.py` checks it.
- A `GitHubRateLimitError` from `build_assessments` (`GET /user`) propagates from `poll`; the engine pauses (step 4) and the previous session facts stay.
- `select_active` picks every `ctx.status_rows` key with cached `IssueData` (session rows incl. closed issues, and launch rows) — the probe asserts every such key is a row.

## ALGORITHM

`SessionsSource.poll`:
```
store = load_sessions_strict()                            # OSError / JSONDecodeError → failing run (previous values stay)
workspace_base = load_vscodeclaude_config()["workspace_base"]   # ValueError (missing / not existing) → failing run
shown = refs with Show on; sessions = [s for s in store["sessions"] if ctx.repos.by_full_name(s["repo"]) in shown]   # unconfigured repos dropped
cached = {ref.full_name: {} for ref in shown}; fill from ctx.snapshot.issues by key[0]    # non-empty dict → misses give unknown facts, never a fetch
with DETECTION_LOCK: assessments = build_assessments(sessions, cached, fetch_missing=False, decision_log_level=logging.DEBUG)
tbd = load_to_be_deleted(workspace_base); group SessionPart(s, assessments[s["folder"]], Path(s["folder"]).name in tbd) by ctx.repos.canonical_key(s["repo"], s["issue_number"])
return SourceResult(facts={key: Fact(tuple(parts), now)}, global_facts={SESSIONS_SUMMARY: Fact(len(sessions), now)})
```

`is_active_status(labels, catalogue)`:
```
if not labels: return False                  # no status label → not active
if len(labels) > 1: return True              # 2+ → active
info = catalogue.status(labels[0]); return info is None or not info.default   # unknown → active; default (01) → not active; 01b active
```

`select_active`:
```
for key, issue in issues.items(): if issue["state"] != "open": continue
    labels = status_labels(issue["labels"])
    if is_active_status(labels, ctx.labels) or (labels == [ctx.labels.default_status] and ctx.me and ctx.me.casefold() in {a.casefold() for a in issue["assignees"]}): pick
pick every key in ctx.status_rows that is in issues            # closed session issues included
```

`StatusContributor.contribute`:
```
mem = ctx.memory.get(key); labels = (mem.pending_label.label,) if mem and mem.pending_label else tuple(status_labels(issue["labels"]))
draft.status_labels = labels
len 1 and known → draft.status = info; draft.category = info.category
len ≥ 2 → raise_attention(DARK_RED, "2+ status labels: …"); unknown → raise_attention(DARK_RED, f"unknown status label {label}")
assignees = issue["assignees"]; assignment = "none" if not assignees else "me" if ctx.me matches casefolded else "other"
```

`NextActionContributor.contribute` (first match wins; context rows get nothing):
```
if draft.context: return
fact = facts.get(SESSIONS); parts = [p for p in (fact.value or ()) if not p.to_be_deleted] if fact else []
row = ctx.status_rows.get(key); summary = ctx.global_facts.get(SESSIONS_SUMMARY); unknown = summary is None or summary.error is not None
fact and fact.error         → f"sessions error: {fact.error}"
len(parts) >= 2             → "duplicate sessions" + raise_attention(DARK_RED, "2+ sessions for this issue")
row and row.folder is None and unknown → "sessions unknown"
row                         → row.action (unchanged, SKIP texts included)
draft.held                  → f"held: {draft.hold_reasons[0].text}"
draft.status is None and draft.status_labels → "check status labels"
category bot_pickup / bot_busy → "bot: waiting" / "bot: running"
assignees                   → "assigned to " + ", ".join(f"@{a}" for a in assignees)
else                        → "unassigned"
why += p.assessment.to_explain().splitlines() for each part; if row and row.folder: why += [f"Folder: {row.folder}", f"Git: {row.git}", f"VS Code: {row.vscode}"]
```

## DATA

- `SESSIONS` fact per canonical `IssueKey`: `tuple[SessionPart, ...]` (2+ = duplicate sessions); `SESSIONS_SUMMARY` = number of sessions of shown repos.
- `RowView.next_action` / `why` as above; duplicate rows have `Attention.DARK_RED`.

## Tests (write first; paths relative to `tests/hub/core/`)

- `sources/test_sessions.py` (monkeypatch in the `sessions` source module): unreadable sessions file and missing `workspace_base` raise from `poll`; `build_assessments` gets `fetch_missing=False`, `decision_log_level=logging.DEBUG`, a dict with every shown repo key and only snapshot issues, and runs while `DETECTION_LOCK` is held; sessions of an unconfigured repo or a Show-off repo are not assessed; a session spelled `OWNER/Repo` lands on the canonical key; two sessions for one key → one fact with two parts; `to_be_deleted` flag set from `load_to_be_deleted`; `SESSIONS_SUMMARY` value; a `GitHubRateLimitError` from `build_assessments` propagates.
- `test_engine_sessions.py` (engine with the real `SessionsSource`, monkeypatched G2 calls, fake `issue_cache` source): an unreadable sessions file after a good run keeps the previous session facts with `Fact.error`, sets `SourceState.last_error`, and no row turns into "Create and start"; a rate limit from the sessions source pauses github sources, previous facts stay.
- `test_warn_once.py` (caplog): the same WARNING through `mcp_coder.workflows.vscodeclaude.status` logged once across repeated calls; a different message logged; INFO / DEBUG unaffected; after `remove` the WARNING logs again; `engine.start()` / `stop()` install and remove it.
- `rows/test_basic.py` (fixture catalogue incl. `status-01b`): active-status table (no label → not active; 01 → not active; 01b → active; unknown → active; 2+ → active); default status assigned to me picked only while open (`me` compared casefolded; `me=None` → not picked); closed issue with a `status_rows` entry picked; `status_rows` key without cached `IssueData` → no row (through `run_selectors`); `all_open` picks open issues only; in the All scope rows not picked by `active` are context rows.
- `assess/test_status.py`: pending label overrides cached labels; single known label → `StatusInfo` + category; 2+ and unknown → `None` + dark red reason; none → `None`, no attention; assignment me / other / none.
- `assess/test_next_action.py`: every table row in order (sessions error, duplicate sessions with dark red, `sessions unknown` before the first success and while in error, `status_rows` text unchanged incl. `!! …` SKIP text, held via a fake hold contributor with `order` 200, check status labels, bot waiting / running, assigned to @login, unassigned); context rows get no next action; why lines contain `to_explain()` lines plus Folder / Git / VS Code.
