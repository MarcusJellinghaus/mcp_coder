# Step 4 — `HubSnapshot.launch_repos`, the change line, "no repo enabled" footers

See `pr_info/steps/summary.md` (rows "No repo enabled" and "One change line").

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_4.md`).
> Implement step 4 only, test first: add `HubSnapshot.launch_repos`, fill it in
> `publish._envelope` via `cycles.base.launch_repo_sets`, log the change line
> from the publish worker via `launch_notices.log_launch_changes`, and render
> `Bot · no repo enabled` / `sessions · no repo enabled` (yellow) in the two
> footer segments. Run the checks from `.claude/CLAUDE.md` and commit once.

## WHERE

- `src/mcp_coder/hub/core/model.py` (`HubSnapshot`)
- `src/mcp_coder/hub/core/cycles/base.py` (`launch_repo_sets`, `no_executor_repos`)
- `src/mcp_coder/hub/core/publish.py` (`_envelope`)
- `src/mcp_coder/hub/core/launch_notices.py` (`log_launch_changes`)
- `src/mcp_coder/hub/core/engine.py` (`_publish`)
- `src/mcp_coder/hub/core/footer/launch_bot.py`, `src/mcp_coder/hub/core/footer/sessions.py`
- `tests/hub/core/cycles/test_base.py`, `tests/hub/core/test_publish.py`, `tests/hub/core/test_launch_notices.py`, `tests/hub/core/footer/test_launch_bot.py`, `tests/hub/core/footer/test_sessions.py`

## WHAT

```python
# model.py
@dataclass(frozen=True)
class HubSnapshot:
    ...
    launch_repos: Mapping[str, tuple[RepoName, ...]] = field(default_factory=dict)
    """Repo set per launch toggle (``"bot"``, ``"interactive"``); a key only while the
    global toggle is on without ``--no-launch`` and without a ``config_error``; ``()`` = no repo enabled."""

# cycles/base.py
TOGGLES: tuple[Toggle, ...] = ("interactive", "bot")
def launch_repo_sets(registry, settings, options, config_error: str | None) -> dict[str, tuple[RepoName, ...]]: ...
def no_executor_repos(registry, settings) -> tuple[RepoName, ...]:
    """Shown repos with per-repo bot on, left out of the bot set for missing executor config."""

# launch_notices.py
def log_launch_changes(old: Mapping[str, tuple[RepoName, ...]], new: Mapping[str, tuple[RepoName, ...]],
                       registry: RepoRegistry, settings: Settings) -> None: ...

# footer
NO_REPO_TEXT = "no repo enabled"
```

`engine._publish`: keep `prev = self._snapshot` before replacing it; after `self._snapshot = snapshot`
call `log_launch_changes(prev.launch_repos, snapshot.launch_repos, inputs.registry, inputs.settings)`
inside the existing try/except style (never raises out of `_publish`).

## ALGORITHM

```
launch_repo_sets(registry, settings, options, config_error):
  if config_error is not None or options.no_launch: return {}
  return {t: cycle_repos(t, ...) for t in TOGGLES if settings.get(f"launch.{t}")}
  # an unreadable config.toml empties the registry: no key → no "no repo enabled" footer
  # and no WARNING sending the user to Settings → Repos…; the config error stays the visible cause

log_launch_changes(old, new, registry, settings):
  for toggle, repos in new.items(): if old.get(toggle) == repos: continue
    log = getLogger(bot LOGGER_NAME if toggle == "bot" else launch LOGGER_NAME); label = "Launch bot"/"Launch interactive"
    if not repos: log.warning("%s is on but no repo is enabled: tick repos in Settings → Repos…", label)
    else: line = f"{label}: {', '.join(repos)}"; for bot append "; left out (no executor_job_path): …" when no_executor_repos
          log.info(line)
```

Footer `render_launch_bot`: first `if snapshot.launch_repos.get("bot") == (): return FooterItem("Bot · no repo enabled", tooltip, Attention.YELLOW)`,
tooltip: `Launch bot is on, but no shown repo is enabled for it: tick repos in Settings → Repos… (a repo needs executor_job_path in config.toml).`
`render_sessions`: same check on `"interactive"` → `sessions · no repo enabled` (yellow), tooltip naming Settings → Repos….

## DATA

- Missing key = toggle off, `--no-launch` or `config_error` set → no "no repo enabled" anywhere. `_envelope` passes `inputs.config_error`.
- A key disappearing (e.g. `config.toml` becomes unreadable) logs nothing, so no WARNING about Settings → Repos… appears while the config error is the cause.

## Tests (write first)

- `test_base.py`: `launch_repo_sets` — global off → key missing; `--no-launch` → `{}`; `config_error` set with both toggles on (empty registry) → `{}`; all repos excluded → `()`; `no_executor_repos` lists a shown repo with default bot on and no job path, not one with explicit `false`.
- `test_publish.py`: full and footer-only publishes carry `launch_repos`; with `config_error` set and Launch bot on, `launch_repos == {}`, the footer has no `Bot · no repo enabled` item and no WARNING is logged on `mcp_coder.hub.bot` (`caplog`).
- `test_launch_notices.py`: first appearance of `()` → one WARNING on `mcp_coder.hub.bot`; unchanged → nothing; non-empty → INFO with repos and the left-out list; interactive uses `mcp_coder.hub.launch`; a key disappearing logs nothing.
- `footer/test_launch_bot.py`: `launch_repos={"bot": ()}` → yellow `Bot · no repo enabled`, also when an older run state exists; missing key → existing behaviour.
- `footer/test_sessions.py`: `{"interactive": ()}` → yellow `sessions · no repo enabled`.
