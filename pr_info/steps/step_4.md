# Step 4 — `MemorySettingsStore`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`)
test-first: write the tests below, then add the subclass to `hub/core/settings.py`. One
commit.

## WHERE

- `src/mcp_coder/hub/core/settings.py`
- New: `tests/hub/core/test_settings_memory.py`

## WHAT

```python
class MemorySettingsStore(SettingsStore):
    """Loads ``hub.json`` once; every change stays in memory, no file is written."""

    def _persist_locked(self) -> None:
        """Keep the change in memory only."""

    def start_writer(self) -> None:
        """Start no writer thread."""
```

## HOW

- `SettingsStore.update`, `migrate_launch_defaults` and `close()` all write only through
  `_persist_locked` / the writer thread; with both overridden nothing reaches disk
  (`close()` saves only when `_dirty`, which stays `False`).
- Docstring: used by the headless watch engine (D-31) so a watch never overwrites settings
  changed in a running hub window.

## DATA

Same API as `SettingsStore`.

## Tests (`test_settings_memory.py`)

- `hub.json` with content and without `settings_version`; record its bytes and the
  folder's file list. `MemorySettingsStore(path)`: the saved values are read; `update`
  changes `get`; `migrate_launch_defaults(["repo"])` returns `("repo",)` and sets
  `repos.repo.bot` false in memory; `start_writer()`, `close()`. Afterwards the bytes and
  the file list are unchanged (no `.bak`, `.tmp`, `.corrupt-*`).
- Missing `hub.json`: after `update` and `close()` no file exists in the folder.
- A change callback set with `set_on_change` still fires on `update`.
