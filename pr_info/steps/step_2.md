# Step 2 — Pure stages: view modes, `assess_row`, filters, `FlatGrouper`, selector runner; shared fixtures

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`), plus issue #1569's "Highlight stage", "Filter stage", "Row selectors", "Row assessment" and "Grouping" rows. Step 1 is merged. Implement step 2 only, test first: create the shared fixtures, write the table tests, then the pure functions. No threads, no I/O. In this same step, add `vulture_whitelist.py` entries for every field and protocol slot added here but not yet used. Run pylint, pytest (fast unit run), mypy, lint-imports and vulture; format; one commit.

## WHERE

- `src/mcp_coder/hub/core/view_modes.py`, `filters.py`, `groups.py` (new)
- `src/mcp_coder/hub/core/assess/base.py`, `rows/base.py` (extend)
- `tests/hub/conftest.py` (new, shared by every later step; applies to every subfolder of `tests/hub/`), `tests/hub/core/test_view_modes.py`, `tests/hub/core/test_filters.py`, `tests/hub/core/test_groups.py`, `tests/hub/core/assess/test_base.py` (`assess_row`), `tests/hub/core/rows/test_base.py` (`run_selectors`), with `__init__.py` in `tests/hub/core/assess/` and `tests/hub/core/rows/`

## WHAT

### `view_modes.py`

```python
ACTIVE = ViewMode("active", "Active", 10, "active", "colours")
ALL = ViewMode("all", "All", 40, "all", "colours")
VIEW_MODES: list[ViewMode] = [ACTIVE, ALL]

def resolve_view_mode(modes: Sequence[ViewMode], mode_id: str | None) -> ViewMode     # unknown → the "active" mode
def apply_highlight(rows: Sequence[RowView], mode: ViewMode, links: LinkIndex) -> tuple[RowView, ...]
```

### `filters.py`

```python
@dataclass(frozen=True)
class Filters:
    show_bot: bool = True; show_human: bool = True; show_unassigned: bool = True
    @classmethod
    def from_settings(cls, settings: Settings) -> "Filters"
    def to_dict(self) -> dict[str, bool]

def _passes(row: RowView, filters: Filters) -> bool      # private; `row_passes` is F8's name, not H1a's
def apply_filters(rows: Sequence[RowView], filters: Filters) -> tuple[RowView, ...]
```

### `groups.py`

```python
class Grouper(Protocol):
    def group(self, rows: Sequence[RowView], links: LinkIndex, issues: Mapping[IssueKey, IssueData]) -> list[GroupNode]: ...
class FlatGrouper:  # every row top-level: GroupNode(key=row.key, label=row.title, row=row, children=[], summary=None)
GROUPER: Grouper = FlatGrouper()
```

### `assess/base.py`

```python
@dataclass
class RowDraft:                     # mutable; contributors write into it
    context: bool = False                        # set by assess_row before any contributor runs (read-only for them)
    status: StatusInfo | None = None
    status_labels: tuple[str, ...] = ()          # resolved status labels (2+ / unknown → status None)
    category: Literal["human_action", "bot_pickup", "bot_busy"] | None = None
    assignment: Literal["me", "other", "none"] = "none"
    attention: Attention = Attention.NONE
    attention_reasons: list[str] = field(default_factory=list)
    held: bool = False; hold_reasons: list[HoldReason] = field(default_factory=list)
    next_action: str = ""; why: list[str] = field(default_factory=list); inline_action: str | None = None
    cells: dict[str, object] = field(default_factory=dict)
    def raise_attention(self, level: Attention, reason: str) -> None   # attention = max; reason appended
    def set_cell(self, key: CellKey[T], value: T) -> None

def assess_row(facts: RowFacts, ctx: AssessContext, contributors: Sequence[RowContributor], *,
               selected_by: tuple[str, ...], stale: frozenset[str]) -> RowView
```

### `rows/base.py`

```python
def run_selectors(selectors: Sequence[RowSelector], scope: Scope, issues: Mapping[IssueKey, IssueData],
                  facts: Mapping[IssueKey, RowFacts], ctx: AssessContext) -> dict[IssueKey, tuple[str, ...]]
```

### `tests/hub/conftest.py` (self-contained, no imports from other test packages)

- `make_issue(number, *, repo="owner/repo", labels=(), state="open", assignees=(), title=None, updated_at="2026-01-01T00:00:00Z") -> IssueData`
- `make_catalogue() -> LabelCatalogue` — fixture catalogue built with `catalogue_from_config`: `status-01:created` (default, human_action), `status-01b:analysed-awaiting-blocker` (human_action), `status-02:awaiting-planning` (bot_pickup), `status-03:planning` (bot_busy), `status-04:plan-review` (human_action).
- `make_registry(*names) -> RepoRegistry` — `RepoRef(name, full_name=f"owner/{name}", …, order=i)`.
- `make_context(**overrides) -> AssessContext`, `make_row_facts(issue, *, repo=None, parts=None) -> RowFacts`, `make_row(**overrides) -> RowView`, `make_snapshot(*, rows=(), issues=None, **overrides) -> HubSnapshot`.
- `FakeEngine` — holds scripted snapshots; `on_snapshot` callback; `emit_next()`; `run_action(action_id, key=None, repo=None) -> Future[ActionResult]` delegating to a `FakeActionRunner`.
- `FakeActionRunner(results: Mapping[str, ActionResult])` — records `(action_id, key, repo)` calls, returns resolved futures.
- Pytest fixtures wrapping the above (`catalogue`, `registry`, `snapshot_builder`, `fake_engine`).

## HOW

- `assess/base.py` imports `model`, `labels`; `rows/base.py` imports `model`. No engine import.
- `Filters.from_settings` reads `filters.show_bot` / `show_human` / `show_unassigned`.

## ALGORITHM

`apply_highlight`:
```
colours → dimmed False for all; active → dimmed = row.context; next → dimmed = row.key not in links.next_to_pick
return tuple(dataclasses.replace(r, dimmed=...) for r in rows)
```

`_passes(row, f)` (independent predicates, all must hold):
```
if row.category is None: return True                                  # never hidden
if row.category in ("bot_pickup", "bot_busy") and not f.show_bot: return False
if row.category == "human_action" and not f.show_human: return False
past_01 = row.status is not None and not row.status.default
if past_01 and row.assignment == "none" and not f.show_unassigned: return False
return True
```

`assess_row`:
```
issue = facts.issue.value; context = "active" not in selected_by; draft = RowDraft(context=context)
for c in sorted(contributors, key=order): c.contribute(facts, ctx, draft)
mem = ctx.memory.get(facts.key)
return RowView(key, repo_name=facts.repo.name, title, url, selected_by, context, draft fields...,
               cells=CellMap(draft.cells), priority=(0, issue["updated_at"] or "", facts.repo.order, number),
               stale=stale, next_to_pick=key in ctx.links.next_to_pick, dimmed=False, busy=mem.busy if mem else None)
```

`run_selectors`:
```
picked: dict[str, frozenset] = {}; by_key: dict[key, list[str]] = {}
for s in sorted([s for s in selectors if scope in s.scopes], key=order):
    keys = frozenset(k for k in s.select(issues, facts, dict(picked), ctx) if k in issues)   # cached keys only
    picked[s.name] = keys; for k in keys: by_key[k].append(s.name)
return {k: tuple(names) for k, names in by_key.items()}
```

## DATA

- `run_selectors` → `{IssueKey: ("active", "all_open")}`; insertion order of `picked` = run order.
- `FlatGrouper().group(rows, …)` → one `GroupNode` per row, same order.

## Tests (write first; paths relative to `tests/hub/core/`)

- `test_view_modes.py`: `resolve_view_mode` unknown / `None` → Active; table over three fake `ViewMode`s (`colours`, `active`, `next` with stubbed `next_to_pick`) × context / non-context rows → exact `dimmed`.
- `test_filters.py`: the issue's filter truth table, one parametrised case per row × filter combination: bot rows need Show bot; human rows need Show human; past-01 unassigned (bot rows included) need Show unassigned; status 01 (default) unaffected by Show unassigned; category `None` never hidden; `Filters()` defaults all on; `from_settings` with defaults.
- `test_groups.py`: `FlatGrouper` keys / labels / order; empty input.
- `assess/test_base.py`: contributors applied by `order` regardless of list order; attention is the max, reasons and `why` append; `context` from `selected_by`; `priority == (0, updated_at, repo order, number)`; `busy` from memory; `next_to_pick` from links; a fake contributor reads a global fact through `ctx.global_facts`.
- `rows/test_base.py`: only selectors whose scopes contain the scope run, in `order`; a later selector receives `selected` with each earlier selector's name → keys (registration order) and the `AssessContext`; keys without cached `IssueData` are dropped; `selected_by` lists every picking selector.
