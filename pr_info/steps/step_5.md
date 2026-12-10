# Step 5 — Toolbar tooltips list the repo sets

See `pr_info/steps/summary.md` (row "No repo enabled"; architectural change "UI").
#1729 later carries this tooltip over to its push buttons.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`).
> Implement step 5 only, test first: on each snapshot, set the tooltips of the
> Launch interactive / Launch bot toolbar actions to their base tooltip plus
> the repo set from `snapshot.launch_repos`. Follow the existing patterns in
> `tests/hub/ui/test_window_chrome.py`. Run the checks from `.claude/CLAUDE.md`
> and commit once.

## WHERE

- `src/mcp_coder/hub/ui/window_chrome.py`
- `src/mcp_coder/hub/ui/main_window.py` (`_on_snapshot`)
- `tests/hub/ui/test_window_chrome.py`

## WHAT

```python
_LAUNCH_PREFIX = "launch."

def launch_tooltip(toggle: ui_registry.ToolbarToggle, repos: tuple[str, ...] | None) -> str | None:
    """Return the toggle's tooltip plus a ``<label>: a, b`` / ``<label>: no repo enabled`` line;
    the base tooltip alone while the toggle is off (``repos`` is None)."""

class WindowChrome:
    def update_launch_tooltips(self, snapshot: HubSnapshot) -> None:
        """Set each ``launch.*`` toggle action's tooltip from ``snapshot.launch_repos``; only on change."""
```

`main_window._on_snapshot`: call `self.update_launch_tooltips(snapshot)` after the footer.

## ALGORITHM

```
for toggle in TOOLBAR_TOGGLES with key starting "launch.":
  act = self.toggle_actions.get(toggle.id); if act is None: continue
  repos = snapshot.launch_repos.get(toggle.key.removeprefix("launch."))
  text = launch_tooltip(toggle, repos) or ""
  if act.toolTip() != text: act.setToolTip(text)
```

## DATA

- Example: `"<LAUNCH_BOT_TOOLTIP>\n\nLaunch bot: mcp_coder, mcp-workspace"`.

## Tests (write first)

- `launch_tooltip`: None → base tooltip; `()` → `… no repo enabled`; `("a", "b")` → `Launch bot: a, b`.
- Window test: a snapshot with `launch_repos={"bot": ("a",)}` sets the Launch bot action tooltip; the filter toggles are untouched; a repeated snapshot does not call `setToolTip` again (or: tooltip unchanged).
