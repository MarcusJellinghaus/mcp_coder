# Step 2 — `prs.unlinked` setting and the `pr_health` refresh on change

## LLM prompt

Read `pr_info/steps/summary.md`, then implement **this step only**
(`pr_info/steps/step_2.md`). Write the tests first, then the code. Run mypy, ruff and
the pytest command below; all must pass. One commit.

## WHERE

- `src/mcp_coder/hub/core/settings.py` (modify `DEFAULTS`)
- `src/mcp_coder/hub/core/sources/pr_health.py` (add constants and helper)
- `src/mcp_coder/hub/core/engine.py` (modify `_on_settings_change`)
- `tests/hub/core/sources/test_pr_health_settings.py` (new; `unlinked_mode` only)
- `tests/hub/core/test_engine_pr_health_refresh.py` (new; engine behaviour, next to
  `tests/hub/core/test_engine_local_favourites.py`)

## WHAT

```python
# settings.py
DEFAULTS = {..., "prs": {"unlinked": "mine"}}

# sources/pr_health.py
UnlinkedMode = Literal["mine", "all", "none"]
UNLINKED_KEY = "prs.unlinked"
UNLINKED_MODES: tuple[UnlinkedMode, ...] = ("mine", "all", "none")

def unlinked_mode(settings: Settings) -> UnlinkedMode:
    """Return the saved mode; anything outside UNLINKED_MODES reads as "mine"."""
```

## HOW

- `engine.py`: import `SOURCE_NAME as PR_HEALTH` from `.sources.pr_health`. In
  `_on_settings_change`, use `path` (no longer `del` it). When
  `path == UNLINKED_KEY and PR_HEALTH in self._sources`, call `self.refresh(PR_HEALTH)`.
  Keep the existing re-publish and cycle logic. `engine.py` is at 674 lines (cap 750),
  so add no more than a few lines.

## ALGORITHM

```
unlinked_mode(settings):
    value = settings.get(UNLINKED_KEY)
    return value if value in UNLINKED_MODES else "mine"
```

## DATA

`UnlinkedMode` literal. No new stored structure beyond `prs.unlinked` (a string).

## Tests (write first)

`tests/hub/core/sources/test_pr_health_settings.py` (`unlinked_mode` only):

- Default `Settings({})` → `"mine"`; `"all"`, `"none"` and `"mine"` round-trip; `"ALL"`,
  `3`, `None` and `[]` → `"mine"`.

`tests/hub/core/test_engine_pr_health_refresh.py` (engine behaviour):

- `store.update("prs.unlinked", lambda _: "all")` requests a `pr_health`
  refresh. A different path (e.g. `filters.show_bot`) does not. Follow the
  engine-construction helpers of `tests/hub/core/test_engine_local_favourites.py` /
  `tests/hub/conftest.py`, and assert via the engine's refresh request (monkeypatch
  `engine.refresh` or check the scheduler request the way existing engine tests do).

## Checks

```
mcp__mcp-tools-py__run_pytest_check(markers=[<unit filter>], extra_args=["tests/hub/core/sources/test_pr_health_settings.py", "tests/hub/core/test_engine_pr_health_refresh.py", "tests/hub/core/test_settings.py"])
mcp__mcp-tools-py__run_mypy_check
mcp__mcp-tools-py__run_ruff_check
```
