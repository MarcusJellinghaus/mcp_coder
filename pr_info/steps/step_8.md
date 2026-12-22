# Step 8 — vscodeclaude on the model: nested `VSCodeClaude` object

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

The `vscodeclaude` block becomes a typed nested object, `None` when absent; the
vscodeclaude package stops handing the raw block around. Its own loaders and lookup
helpers are deleted.

## WHERE

- `config/label_config.py` — `VSCodeClaude`; `StatusInfo.vscodeclaude`; `commands` and
  `session_eligible` become properties; `_validate_shape` checks the block's fields.
- `workflows/vscodeclaude/config.py` — delete `_load_labels_config`, `get_vscodeclaude_config`,
  `get_status_internal_id` and the raw imports.
- `workflows/vscodeclaude/issues.py` — delete `_load_labels_config`, `get_human_action_labels`;
  `is_status_eligible_for_session`, `status_requires_linked_branch`, `_is_issue_eligible`,
  `_filter_eligible_vscodeclaude_issues` read the model.
- `workflows/vscodeclaude/__init__.py` — drop `get_human_action_labels` from imports and `__all__`.
- `workflows/vscodeclaude/{helpers,startup_script,status_file,workspace}.py` — `get_vscodeclaude_config(status)`
  → `.vscodeclaude` of `load_label_catalogue().status(status)`.
- `workflows/vscodeclaude/status.py:17,569` — `get_status_internal_id(status)` → `labels.status(status)` and `.internal_id`.
- `tests/hub/catalogue_config.py` and any other test data with a `vscodeclaude` block: add
  `emoji`, `display_name`, `stage_short` (required by the schema).

## WHAT

```python
@dataclass(frozen=True)
class VSCodeClaude:
    """The vscodeclaude block of a workflow label."""
    emoji: str
    display_name: str
    stage_short: str
    commands: tuple[str, ...] = ()
    requires_branch: bool = False

@dataclass(frozen=True)
class StatusInfo:
    ...
    vscodeclaude: VSCodeClaude | None = None
    @property
    def commands(self) -> tuple[str, ...]: ...      # () without the block
    @property
    def session_eligible(self) -> bool: ...         # bool(self.commands)

# workflows/vscodeclaude/issues.py — one-line reads of the model, kept because of their many callers
def is_status_eligible_for_session(status: str) -> bool: ...
def status_requires_linked_branch(status: str) -> bool: ...
```

## HOW

- `_status_info` builds `VSCodeClaude(...)` from the block, `None` without it; `step` stays derived
  (first command, else `STEP_OF_LABEL`).
- Validation (`_validate_shape`): when the block is present, `emoji`, `display_name`, `stage_short` are
  required str; `commands` a list of str; `requires_branch` bool; `color` str. `color` is validated
  but not stored: no code reads it (vulture), and `labels_schema.md` documents it (step 15).
- `is_status_eligible_for_session(status)`: `(info := load_label_catalogue().status(status)) is not None and info.session_eligible`.
  `status_requires_linked_branch(status)`: same lookup, `info.vscodeclaude is not None and info.vscodeclaude.requires_branch`.
  No rule is re-implemented; both only resolve the name.
- Display callers: `helpers.py` → `block.display_name if block else status.upper()`; `startup_script.py`
  → `commands = list(block.commands) if block else []`, `emoji = block.emoji if block else "📋"`
  (the list-of-str check there stays harmless or is removed as now guaranteed by validation — remove it
  and its test); `status_file.py` → emoji; `workspace.py` → `stage_short`.
- `_is_issue_eligible(issue, labels, github_username)`:
  `labels.only_label_in("human_action", issue["labels"]) is not None and ignore_reason(issue, labels) is None and github_username in issue["assignees"]`.
- A broken file raises `ValueError` from the accessor; in `issues.py` the existing cache-error handling
  catches it and the API fallback fails too (accepted).

## ALGORITHM

```
block = entry.get("vscodeclaude")
vsc = None if block is None else VSCodeClaude(block["emoji"], block["display_name"], block["stage_short"],
                                              tuple(block.get("commands", ())), bool(block.get("requires_branch", False)))
step = vsc.commands[0] if vsc and vsc.commands else STEP_OF_LABEL.get(name)
```

## DATA

`VSCodeClaude | None` on every `StatusInfo`.

## TESTS

- `tests/config/test_label_catalogue.py`: block → object; absent → `None`; `commands`/`session_eligible`
  properties; validation cases (missing `emoji`, non-bool `requires_branch`, non-str `color`).
- `tests/workflows/vscodeclaude/test_types.py` `TestLabelsJsonVscodeclaudeMetadata`: read
  `load_label_catalogue()` instead of opening `labels.json`; same assertions on the typed fields.
- `tests/workflows/vscodeclaude/conftest.py`, `test_config.py`, `test_helpers.py`, `test_issues.py`,
  `test_issues_eligibility.py`, `test_startup_script.py`, `test_status*.py`, `test_workspace*.py`,
  `test_assessment_*.py`, `test_cleanup_outcomes.py`, `test_rate_limit_reraise.py`: patches of
  `get_vscodeclaude_config` / `_load_labels_config` / `get_status_internal_id` /
  `get_human_action_labels` become patches of `load_label_catalogue` in the consuming module
  (or none with the shipped labels).
- `tests/hub/test_awaiting_blocker_loop.py`, `tests/workflows/coordinator/test_issue_stats.py`:
  remove their uses of the deleted vscodeclaude helpers.
- Hub tests whose data lacks the three block fields.
- Direct `StatusInfo(...)` constructions that pass `session_eligible=` or `commands=` (e.g.
  `tests/hub/core/actions/test_assign.py:38`): pass `vscodeclaude=VSCodeClaude(...)` with commands for an
  eligible status, or `None`, since `session_eligible` and `commands` become derived properties.
  Find them with a search for `session_eligible=` and `commands=` under `tests/`.
- Slow / integration tests: none.
