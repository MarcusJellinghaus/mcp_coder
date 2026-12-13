# Step 4 — Engine setter `set_extra_labels`

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_4.md`) only.
Steps 1–3 are done. Write the tests first, then the code. One commit: tests +
implementation, checks passing.

## WHERE
- Modify `src/mcp_coder/hub/core/engine_commands.py`
- Modify `src/mcp_coder/hub/ui/base.py` (`HubEngineLike`)
- Modify `tests/hub/fakes.py` (`FakeEngine`)
- Create `tests/hub/core/test_engine_extra_labels.py` (model it on `tests/hub/core/test_engine_local_favourites.py`)
- Modify `tests/hub/test_fixtures.py` (fake setter test)

## WHAT
```python
# EngineCommands
def set_extra_labels(self, labels: Sequence[str]) -> Future[None]:
    """Save the chosen labels (cleaned) and re-publish without a poll.

    ``notify=False``: the change callback would refresh ``issue_cache`` and
    stop cycles, neither of which a display option needs.
    """
    self._store.update(EXTRA_LABELS_KEY, lambda _old: clean_extra_labels(labels), notify=False)
    return self._publish_workers.submit(self._publish)

# HubEngineLike (Protocol)
def set_extra_labels(self, labels: Sequence[str]) -> Future[None]:
    """Save the labels shown in addition and re-publish without a poll."""

# FakeEngine — same shape as set_local_favourite
self.extra_labels_set: list[list[str]] = []   # in __init__
def set_extra_labels(self, labels: Sequence[str]) -> Future[None]:
    # write through self.settings with clean_extra_labels, record list(labels),
    # emit a pending scripted snapshot if any, return _resolved_none()
```

## HOW
Import `EXTRA_LABELS_KEY`, `clean_extra_labels` from `.rows.extra_labels` in
`engine_commands.py` (it already imports `rows.favourites`), and in `tests/hub/fakes.py`.

## DATA
`hub.json` after `set_extra_labels(["bug", "BUG", "hub"])`: `{"view": {"extra_labels": ["bug", "hub"]}}`.

## Tests
- `test_engine_extra_labels.py`: setter stores the cleaned list, re-publishes without a poll, and the next snapshot has the "Label: bug" group for a label-only `bug` issue; `set_extra_labels([])` removes it.
- `test_fixtures.py`: fake setter writes the store, records the call, emits a pending snapshot first.
