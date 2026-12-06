# Step 8 — Scale test (10,000 rows)

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_8.md`. Implement step 8
> only (a test; production changes only if the bound fails), then run all checks
> listed under "Rules for every step" in the summary (including the
> `hub_ui_integration` run). Produce exactly one commit.

## WHERE

- Create `tests/hub/ui/test_scale.py` (`hub_ui_integration`)
- `src/mcp_coder/hub/ui/tree_model.py` only if a phase exceeds the bound

## WHAT

```python
REPOS = 10
ISSUES_PER_REPO = 1_000
BOUND_SECONDS = 1.0       # coarse CI bound; the 200 ms target is a UAT check

def _state_with_issues() -> StateView: ...      # 10 repos × 1,000 open issues
def test_publish_10k_rows_under_bound() -> None
def test_model_update_and_sort_10k_rows_under_bound(qtbot: Any) -> None
```

## HOW

- Publish phase: follow the `_view` (returns a `StateView`) / `_inputs` / `_registries`
  helpers of `tests/hub/core/test_publish.py` (copy the minimum needed — test modules don't import
  each other) and call `hub.core.publish.build_snapshot(inputs, registries)` with the
  real registries (`rows.ROW_SELECTORS`, `assess.CONTRIBUTORS`, `links.LINK_INDEX_BUILDERS`,
  `groups.GROUPER`, `footer.SEGMENTS`, `view_modes.VIEW_MODES`) and settings
  `{"view_mode": "all"}`; issues from `make_issue(n, repo=...)` with the fixture
  catalogue's status labels; registry `make_registry(*names)`. The timed call must run
  the whole pipeline with the real registries — selectors → `assess_row` (real
  `CONTRIBUTORS`) → highlight → filter → grouper; never replace a registry by a
  stand-in (`select_all()`, `contributors=[]`) or drop a stage. Build the fixture
  state (issue facts, global parts such as the label catalogue, status rows) so the
  real selectors and contributors accept it. If that is not possible: write one line
  to `pr_info/.blocked.txt` and stop. Assert `len(snapshot.rows) == 10_000` and the
  elapsed `time.perf_counter()` < bound.
- Model phase: apply the 10k snapshot to `HubTreeModel(COLUMNS, [])` (untimed), then
  time applying a follow-up snapshot where 5 rows changed (`dataclasses.replace` on
  `next_action`), and time `model.sort(title_col, Descending)`. Each < bound.
- Do not tighten the bound (CI runs under `--cov` and `-n auto`).

## ALGORITHM

```
t0 = perf_counter(); snap = build_snapshot(...); assert perf_counter() - t0 < 1.0
model.apply_snapshot(snap)
t0 = ...; model.apply_snapshot(snap_with_5_changed_rows); assert < 1.0
t0 = ...; model.sort(title, Descending); assert < 1.0
```

## DATA

- 10,000 `RowView`s in 10,000 flat `GroupNode`s (default grouper).

## Tests

This step is the test. If the model phase fails the bound, make the child / group
lookups in `apply_snapshot` dict-based (key → position) — no other optimisation.
If the publish phase fails the bound (H1a pipeline optimisation is out of scope):
write one line to `pr_info/.blocked.txt` and stop.
