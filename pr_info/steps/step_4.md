# Step 4 — Show the settings notice in the footer

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **this step only**
> (`pr_info/steps/step_4.md`) for issue #1723. Steps 1–3 are done
> (`SettingsLoadProblem` and `SettingsStore.load_problem` exist in
> `src/mcp_coder/hub/core/settings.py`). TDD: write the tests first, then add
> the snapshot field, the publish wiring and the footer segment, and update the
> docs. Run the quality checks — this is the last step, so also run the full
> unit suite once — then format and commit once.

## Precondition

If `src/mcp_coder/hub/core/settings.py` has no `SettingsLoadProblem` class,
write one line to `pr_info/.blocked.txt` and stop.

## WHERE

- `src/mcp_coder/hub/core/model.py` — `HubSnapshot`
- `src/mcp_coder/hub/core/publish.py` — `PublishInputs`, `_envelope`
- `src/mcp_coder/hub/core/engine.py` — `_publish`
- `src/mcp_coder/hub/core/footer/basic.py` — renderer + segment
- `src/mcp_coder/hub/core/footer/__init__.py` — registration
- `tests/hub/core/footer/test_basic.py`
- `tests/hub/core/test_publish_footer_only.py`
- `docs/hub/data-model.md` — §4.11

## WHAT

```python
# model.py (import SettingsLoadProblem next to Settings from .settings)
class HubSnapshot:
    ...
    settings_problem: SettingsLoadProblem | None = None
    """Why the settings did not come from a readable hub.json; ``settings_notice`` footer."""

# publish.py
class PublishInputs:
    ...
    settings_problem: SettingsLoadProblem | None = None

# footer/basic.py
def render_settings_notice(snapshot: HubSnapshot) -> FooterItem | None: ...
SETTINGS_NOTICE = FooterSegment("settings_notice", 25, render_settings_notice, "left")
```

## HOW

- `_envelope` adds `"settings_problem": inputs.settings_problem`, so full and
  footer-only publishes both carry it.
- `HubEngine._publish` passes `settings_problem=self._store.load_problem` to
  `PublishInputs`.
- `footer/__init__.py`: import `SETTINGS_NOTICE` from `.basic`, insert it into
  `SEGMENTS` right after `ENGINE_STATE`.
- Update `footer/basic.py` module docstring to list the new segment.
- No `hub/ui` change: `ui/footer.py` renders any `FooterItem` by `id`.

## ALGORITHM

```text
render_settings_notice(snapshot):
    problem = snapshot.settings_problem
    if problem is None: return None
    return FooterItem(problem.text(), problem.details(), Attention.YELLOW)
```

## DATA

`FooterItem(text=<SettingsLoadProblem.text()>, tooltip=<details()>,
attention=Attention.YELLOW, id="settings_notice", zone="left")`. The record
never changes during a run, so the item stays until the next restart.

## Tests (write first)

`tests/hub/core/footer/test_basic.py`:

- `test_settings_notice_hidden_without_problem`: `make_snapshot()` → `None`.
- `test_settings_notice_restored` / `_defaults`: `make_snapshot(settings_problem=SettingsLoadProblem(...))`
  → `FooterItem(problem.text(), problem.details(), Attention.YELLOW)`; restored
  text contains `restored from backup of`, defaults text contains
  `Launch bot and Launch interactive are off`.
- Update `test_segments_registered_in_order` and
  `test_segment_orders_are_distinct_and_zones_as_listed`: `SETTINGS_NOTICE` /
  `("settings_notice", 25, "left")` after `engine_state`.

`tests/hub/core/test_publish_footer_only.py`:

- `test_settings_problem_reaches_snapshot_and_footer`: `_inputs(_view(),
  settings_problem=problem)` with `_real_registries()` → `build_snapshot(...)[0]`
  has `settings_problem is problem` and a footer item with
  `id == "settings_notice"`; `footer_snapshot(prev, inputs, registries)` keeps
  both.

## Docs (`docs/hub/data-model.md` §4.11)

- New table row after `config_error`:
  `| settings_problem | SettingsLoadProblem \| None | SettingsStore.load_problem: hub.json unreadable at start, restored from hub.json.bak or defaults; settings_notice footer segment | N-01 |`
- Footer segment list: `` `last_fetch` 10, `engine_state` 20, `settings_notice` 25, `rate_limit` 30 — left; ``.

## Quality checks

- Targeted: `mcp__mcp-tools-py__run_pytest_check` with the unit-marker filter and
  `extra_args=["tests/hub/core/footer/test_basic.py", "tests/hub/core/test_publish_footer_only.py", "tests/hub/core/test_publish.py"]`
- Full unit suite once (unit-marker filter, no `extra_args`).
- `mcp__mcp-tools-py__run_mypy_check`, `mcp__mcp-tools-py__run_ruff_check`
- `mcp__mcp-tools-py__run_format_code`, then one commit:
  `feat(hub): footer notice when hub settings were restored or reset`
