# Step 2 — Per-repo defaults on; bot rule in `cycle_repos`

See `pr_info/steps/summary.md` (rows "Master switches" and "Bot repo set").

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Implement step 2 only, test first: flip `repos.*.bot` / `repos.*.interactive`
> to `True` in `DEFAULTS`, add `Settings.saved`, and make `cycle_repos("bot")`
> drop repos without `executor_job_path` unless `bot: true` is saved. Fix the
> tests that assumed default off and update the docs and docstrings that state
> default off. Run the checks from `.claude/CLAUDE.md` and commit once.

## WHERE

- `src/mcp_coder/hub/core/settings.py` (`DEFAULTS`, `Settings.saved`)
- `src/mcp_coder/hub/core/cycles/base.py` (`cycle_repos`)
- `src/mcp_coder/hub/core/settings_ui.py` (`_interactive_value`, `_bot_value` docstrings: default `True`)
- `tests/hub/core/cycles/test_base.py`, `tests/hub/core/test_settings.py`, any other hub test relying on per-repo default off
- `docs/hub/data-model.md`, `docs/hub/data-inventory/hub-memory-and-settings.md`, `docs/hub/data-inventory/repo.md`, `docs/hub/open-decisions.md` (D-28), `docs/hub/requirements.md` (R-60), `docs/hub/architecture.md` (D-28 toggle rule line)

## WHAT

```python
DEFAULTS["repos"] = {"*": {"show": True, "interactive": True, "bot": True}}

class Settings:
    def saved(self, path: str) -> Any:
        """Return the value saved at ``path``; None when not saved (no defaults)."""

def cycle_repos(toggle, registry, settings, options) -> tuple[RepoName, ...]:
    """... for ``bot`` also drops a repo without ``executor_job_path`` unless
    ``repos.<name>.bot`` is saved as ``true`` (it then counts as a config skip)."""
```

## ALGORITHM

```
cycle_repos(toggle, registry, settings, options):
  if options.no_launch or not settings.get(f"launch.{toggle}"): return ()
  for ref in refs sorted by order:
    keep if show and settings.get(f"repos.{name}.{toggle}")
      and (toggle != "bot" or ref.executor_job_path or settings.saved(f"repos.{name}.bot") is True)
```

## DATA

- `Settings.saved` walks `self.data` only; returns `None` for a missing path.

## Tests (write first)

`test_base.py`:
- replace the `defaults-off` case: `{"launch": {"interactive": True}}` with default repos → all shown repos in config order.
- bot: `make_repo_ref` has `executor_job_path=None` → `{"launch": {"bot": True}}` gives `()`; with `repos.a.bot: true` saved → `("a",)`; a ref with an `executor_job_path` (use `dataclasses.replace`) is included by default.
- explicit `false` still excludes; `--no-launch` and global off still give `()`.

`test_settings.py`: `store.get("repos.x.bot") is True` and `repos.x.interactive is True` with an empty store; `launch.*` still `False`; `Settings.saved` returns `None` for defaults-only paths.

Then run the hub tests with the unit filter, fix every failure caused by the new defaults (e.g. tests asserting a repo is *not* covered without a per-repo value — add an explicit `false`).
