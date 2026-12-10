# Step 2 — Per-repo defaults on; bot rule in `cycle_repos`

See `pr_info/steps/summary.md` (rows "Master switches" and "Bot repo set").

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
> Implement step 2 only, test first: flip `repos.*.bot` / `repos.*.interactive`
> to `True` in `DEFAULTS`, add `Settings.saved`, and make `cycle_repos("bot")`
> drop repos without `executor_job_path` unless `bot: true` is saved. Add
> `bot_config_problem` (no job path vs. invalid executor section). In
> Settings → Repos…, show the Bot checkbox unticked and disabled only for a
> repo without `executor_job_path` and no saved `bot: true`. Every other repo,
> including an invalid executor section, shows its value (default on), enabled,
> so it can be unticked. Fix the
> tests that assumed default off and update the docs and docstrings that state
> default off. Run the checks from `.claude/CLAUDE.md` and commit once.

## WHERE

- `src/mcp_coder/hub/core/settings.py` (`DEFAULTS`, `Settings.saved`)
- `src/mcp_coder/hub/core/cycles/base.py` (`cycle_repos`)
- `src/mcp_coder/hub/core/cycles/launch_bot.py` (`BotConfigProblem`, `bot_config_problem`; `bot_config_error` returns its message)
- `tests/hub/core/cycles/test_launch_bot.py` (`bot_config_problem`)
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

# cycles/launch_bot.py
class BotConfigProblem(NamedTuple):
    no_job_path: bool   # True: no executor_job_path; False: executor section fails validate_repo_config
    message: str        # the validate_repo_config message

def bot_config_problem(repo: RepoName) -> BotConfigProblem | None:
    """Why the repo can't be dispatched, split by kind; None when usable."""

def bot_config_error(repo) -> str | None:  # kept: ``problem.message`` or None

# settings_ui.py
def _no_job_path_reason(repo: RepoName, settings: Settings) -> str | None:
    """The problem message when the repo has no ``executor_job_path`` and
    ``bot: true`` is not saved; else None (also for an invalid executor section)."""

def _bot_value(repo, settings, snapshot) -> bool:
    """``repos.<repo>.bot`` (default ``True``); ``False`` while
    ``_no_job_path_reason`` is set — the bot never runs for that repo."""

def _bot_disabled(repo: RepoName, settings: Settings) -> str | None:
    """``_no_job_path_reason(repo, settings)``: only a repo without job path is disabled."""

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

bot_config_problem(repo):
  config = load_repo_config(repo); try validate_repo_config(repo, config) except ValueError as exc:
    return BotConfigProblem(not config["executor_job_path"], str(exc))
  return None

Bot checkbox (Settings → Repos…):
  problem = bot_config_problem(repo); explicit = settings.saved(f"repos.{repo}.bot") is True
  problem is None                       → value = settings.get(...), enabled
  problem.no_job_path, not explicit     → unticked, disabled, message as tooltip (outside cycle_repos, never counted)
  problem.no_job_path, explicit         → ticked, enabled (in cycle_repos, counted in step 6; untick → false)
  invalid section (not no_job_path)     → value = settings.get(...) (default ticked), enabled
                                          (in cycle_repos, counted in step 6; untick → false, out of set and count)

cycle_repos / launch_repos / toolbar tooltip follow the same split: only "no job path and not
explicit true" leaves the bot set; an invalid section stays in it and is reported as skipped.
```

## DATA

- `Settings.saved` walks `self.data` only; returns `None` for a missing path.

## Tests (write first)

`test_base.py`:
- replace the `defaults-off` case: `{"launch": {"interactive": True}}` with default repos → all shown repos in config order.
- bot: `make_repo_ref` has `executor_job_path=None` → `{"launch": {"bot": True}}` gives `()`; with `repos.a.bot: true` saved → `("a",)`; a ref with an `executor_job_path` (use `dataclasses.replace`) is included by default, whether or not its executor section is valid (`cycle_repos` never checks `validate_repo_config`).
- explicit `false` still excludes; `--no-launch` and global off still give `()`.

`test_launch_bot.py`: `bot_config_problem` (patch `load_repo_config`): no `executor_job_path` → `no_job_path=True`; job path set but e.g. `repo_url` missing → `no_job_path=False`; valid config → None; `bot_config_error` returns the same message.

`test_settings_ui.py` (patch `bot_config_problem` where `settings_ui` looks it up), parametrized over (problem, saved value) → (value, disabled):
- no job path, default settings → value False, `_bot_disabled` returns the message (unticked, disabled);
- no job path, `bot: true` saved → value True, `_bot_disabled` None (ticked, enabled);
- invalid executor section, default settings → value True, `_bot_disabled` None (ticked, enabled);
- invalid executor section, `bot: false` saved → value False, `_bot_disabled` None (unticked, enabled);
- no problem, default → value True, enabled; no problem, `false` saved → value False, enabled.
- replace `LAUNCH_BOT.disabled is bot_config_error` with these behaviour checks.

`test_settings_ui_repo_extras.py`: replace the identity checks (`VERIFY.disabled is verify_repo_disabled`, same for `OPEN_REPO_SESSION`) with a call `setting.disabled("a", settings)` returning the patched function's reason.

`test_repo_dialog.py`: the fake `disabled=_no_executor_for_a` takes `(repo, settings)`; add dialog tests: repo without job path and default settings → Bot checkbox unchecked and disabled; with `bot: true` saved → checked and enabled. Repo with an invalid executor section and default settings → checked and enabled, and unchecking it saves `repos.a.bot: false`.

`test_settings.py`: `store.get("repos.x.bot") is True` and `repos.x.interactive is True` with an empty store; `launch.*` still `False`; `Settings.saved` returns `None` for defaults-only paths.

Then run the hub tests with the unit filter, fix every failure caused by the new defaults (e.g. tests asserting a repo is *not* covered without a per-repo value — add an explicit `false`).
