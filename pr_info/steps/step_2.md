# Step 2 — Per-repo defaults on; bot rule in `cycle_repos`

See `pr_info/steps/summary.md` (rows "Master switches" and "Bot repo set").

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Implement step 2 only, test first: flip `repos.*.bot` / `repos.*.interactive`
> to `True` in `DEFAULTS`, add `Settings.saved`, and make `cycle_repos("bot")`
> drop repos without `executor_job_path` unless `bot: true` is saved. In
> Settings → Repos…, show the Bot checkbox unticked and disabled for a repo
> with a `bot_config_error` unless `bot: true` is saved (then ticked and
> enabled, so it can be unticked). Fix the
> tests that assumed default off and update the docs and docstrings that state
> default off. Run the checks from `.claude/CLAUDE.md` and commit once.

## WHERE

- `src/mcp_coder/hub/core/settings.py` (`DEFAULTS`, `Settings.saved`)
- `src/mcp_coder/hub/core/cycles/base.py` (`cycle_repos`)
- `src/mcp_coder/hub/core/settings_ui.py` (`_interactive_value` docstring: default `True`; `RepoSetting.disabled` signature; `_bot_value`; new `_bot_disabled`; `VERIFY` / `OPEN_REPO_SESSION` wrap their repo-only functions)
- `src/mcp_coder/hub/ui/repo_dialog.py` (`_disabled_reason(setting, repo, settings)`)
- `tests/hub/core/cycles/test_base.py`, `tests/hub/core/test_settings.py`, `tests/hub/core/test_settings_ui.py`, `tests/hub/core/test_settings_ui_repo_extras.py`, `tests/hub/ui/test_repo_dialog.py`, any other hub test relying on per-repo default off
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

# settings_ui.py
@dataclass(frozen=True)
class RepoSetting:
    ...
    disabled: Callable[[RepoName, Settings], str | None] | None = None

def _bot_value(repo, settings, snapshot) -> bool:
    """``repos.<repo>.bot`` (default ``True``); ``False`` for a repo with a
    ``bot_config_error`` unless ``bot: true`` is saved — the bot never runs for it."""

def _bot_disabled(repo: RepoName, settings: Settings) -> str | None:
    """``bot_config_error(repo)``, or None when ``bot: true`` is saved (so it can be unticked)."""

LAUNCH_BOT = RepoSetting(..., disabled=_bot_disabled, ...)
VERIFY = RepoSetting(..., disabled=lambda repo, _settings: verify_repo_disabled(repo))  # same for OPEN_REPO_SESSION
```

`repo_dialog.py`: `_disabled_reason(setting, repo, settings)` calls `setting.disabled(repo, settings)`;
the caller passes the `settings` it already reads for `setting.value`.

## ALGORITHM

```
cycle_repos(toggle, registry, settings, options):
  if options.no_launch or not settings.get(f"launch.{toggle}"): return ()
  for ref in refs sorted by order:
    keep if show and settings.get(f"repos.{name}.{toggle}")
      and (toggle != "bot" or ref.executor_job_path or settings.saved(f"repos.{name}.bot") is True)

Bot checkbox (Settings → Repos…):
  error = bot_config_error(repo); explicit = settings.saved(f"repos.{repo}.bot") is True
  error is None   → value = settings.get(...), enabled
  error, explicit → ticked, enabled, error as tooltip (counts as skipped in step 6; untick → false)
  error, not explicit → unticked, disabled, error as tooltip (never in the skipped count)
```

## DATA

- `Settings.saved` walks `self.data` only; returns `None` for a missing path.

## Tests (write first)

`test_base.py`:
- replace the `defaults-off` case: `{"launch": {"interactive": True}}` with default repos → all shown repos in config order.
- bot: `make_repo_ref` has `executor_job_path=None` → `{"launch": {"bot": True}}` gives `()`; with `repos.a.bot: true` saved → `("a",)`; a ref with an `executor_job_path` (use `dataclasses.replace`) is included by default.
- explicit `false` still excludes; `--no-launch` and global off still give `()`.

`test_settings_ui.py` (patch `bot_config_error` where `settings_ui` looks it up), parametrized:
- no `executor_job_path` (error), default settings → `_bot_value` False, `_bot_disabled` returns the error (unticked, disabled);
- broken executor section (error), default settings → same: unticked, disabled;
- error with `repos.a.bot: true` saved → value True, `_bot_disabled` None (ticked, enabled, can be unticked);
- no error, default → value True, enabled; no error, `false` saved → value False, enabled.
- replace `LAUNCH_BOT.disabled is bot_config_error` with these behaviour checks.

`test_settings_ui_repo_extras.py`: replace the identity checks (`VERIFY.disabled is verify_repo_disabled`, same for `OPEN_REPO_SESSION`) with a call `setting.disabled("a", settings)` returning the patched function's reason.

`test_repo_dialog.py`: the fake `disabled=_no_executor_for_a` takes `(repo, settings)`; add a dialog test: repo with a config error and default settings → Bot checkbox unchecked and disabled; with `bot: true` saved → checked and enabled, and unchecking it saves `repos.a.bot: false`.

`test_settings.py`: `store.get("repos.x.bot") is True` and `repos.x.interactive is True` with an empty store; `launch.*` still `False`; `Settings.saved` returns `None` for defaults-only paths.

Then run the hub tests with the unit filter, fix every failure caused by the new defaults (e.g. tests asserting a repo is *not* covered without a per-repo value — add an explicit `false`).
