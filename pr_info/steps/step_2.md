# Step 2 — Typed model, strict validation and cached accessor in `config`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

The typed model moves from `hub/core/labels.py` into `config/label_config.py`, loads
once per process, validates strictly, and is read-only. The hub uses it from there;
`hub/core/labels.py` is deleted. No new fields yet (they land with their users in later steps).

## WHERE

- `src/mcp_coder/config/label_config.py` — receives `Category`, `CATEGORIES`, `AttentionLevel`,
  `StatusInfo`, `LabelCatalogue`, `catalogue_from_config`, `load_label_catalogue`, private
  `_short_name`, `_status_info`; new private `_validate_shape`.
- `src/mcp_coder/hub/core/labels.py` — **deleted**.
- Hub importers switch `from .labels` / `..labels` / `..core.labels` to
  `mcp_coder.config.label_config`: `hub/core/{dependency_chart,legend,links,links_work_order,model,publish,settings_ui}.py`,
  `hub/core/actions/dependency_chart.py`, `hub/core/assess/{base,next_action,whose_turn}.py`,
  `hub/core/rows/basic.py`, `hub/core/watch/{base,epic,epic_run,epic_watch,labels,run}.py`,
  `hub/ui/{chart_dialog,legend}.py`. Find all with a search for `labels import` under `src/mcp_coder/hub`.
- `hub/core/publish.py` module docstring: "reads the bundled `labels.json` once per publish" → "uses the label catalogue (loaded once per process)".

## WHAT

```python
Category = Literal["human_action", "bot_pickup", "bot_busy"]
CATEGORIES: tuple[Category, ...] = ("human_action", "bot_pickup", "bot_busy")
AttentionLevel = Literal["yellow", "red", "dark_red"]

@dataclass(frozen=True)
class StatusInfo:            # fields as today, but:
    category: Category       # required, no longer `| None`
    # name, internal_id, short, color, description, default, attention, failure,
    # session_eligible, step, flow, bots_follow_up, commands — unchanged

@dataclass(frozen=True)
class LabelCatalogue:
    statuses: Mapping[str, StatusInfo]        # MappingProxyType, file order
    default_status: str                       # always set: validation requires one default
    ignore_labels: tuple[str, ...]
    ignore_specs: Mapping[str, IgnoreLabel]   # MappingProxyType, lower-cased keys
    favourite_labels: frozenset[str]
    def status(self, name: str) -> StatusInfo | None: ...
    def ignore_status_label(self, labels: Iterable[str]) -> IgnoreLabel | None: ...  # unchanged

def catalogue_from_config(config: Mapping[str, Any]) -> LabelCatalogue:
    """Validate ``config`` (ValueError on any broken rule), then build the catalogue."""

@functools.cache
def load_label_catalogue() -> LabelCatalogue:
    """Return the bundled catalogue; read once per process, read-only."""

def validate_labels_config(labels_config: Mapping[str, Any]) -> None:
    """Unchanged checks, now preceded by _validate_shape so no check raises KeyError."""
```

## HOW

- Keep the hub's names (`load_label_catalogue`, `catalogue_from_config`, `LabelCatalogue`,
  `StatusInfo`): existing patch targets like `monkeypatch.setattr(publish, "load_label_catalogue", ...)` keep working.
- `load_label_catalogue` body: `catalogue_from_config(load_labels_config(get_labels_config_path()))`
  (the reader becomes private in step 12).
- Delete the lenient handling: `_attention`, `_logged_attention`, the `category in _CATEGORIES else None`
  branch, the `logger` if unused. `attention` is read with `cast(AttentionLevel | None, entry.get("attention"))`
  after validation proved it valid.
- Wrap mappings with `types.MappingProxyType`; build `default_status` from the single `default: true` entry.
- `catalogue_from_config` calls `validate_labels_config(config)` first, then builds.
- `define-labels` still calls `validate_labels_config` itself until step 9; with `_validate_shape`
  it now gets `ValueError` instead of `KeyError` for a missing field.
- Imports in `label_config.py`: stdlib (`functools`, `types`, `dataclasses`, `typing`, `collections.abc`)
  plus `mcp_coder.config.workflow_mapping.STEP_OF_LABEL`. Nothing else.
- Check `config/label_config.py` stays under 750 lines.

## ALGORITHM — `_validate_shape(config)` (runs first in `validate_labels_config`)

```
require config["workflow_labels"] is a list; "ignore_labels"/"hub_labels", when present, are lists
for each workflow entry: it is a dict; internal_id/name/color/description/category are str
    category in CATEGORIES; default/failure/bots_follow_up, when present, are bool
    vscodeclaude, when present, is a dict whose "commands", when present, is a list of str
names unique; internal_ids unique   (ValueError names the duplicate)
for each ignore / hub entry: it is a dict; name/color/description, when present, are str
```

Error messages name the label (`internal_id`, else `name`, else `at index N`) and the field,
in the style of the existing `_validate_label_list` messages.

## DATA

`LabelCatalogue` and `StatusInfo` as above; all collections immutable (`MappingProxyType`,
tuples, frozensets). `asdict`/`deepcopy`/`pickle`/`json.dumps` of the catalogue are not supported (nothing uses them).

## TESTS

- Move `tests/hub/core/test_labels.py` → `tests/config/test_label_catalogue.py`; import from
  `mcp_coder.config.label_config`. Delete the lenient tests: `test_no_default_status`,
  `test_unknown_attention_logged_once`, `test_non_string_attention_reads_as_none`,
  `test_attention_without_internal_id_does_not_raise`. Configs with `"workflow_labels": []` or
  without a default label get a default entry (use `minimal_labels_config()`).
- New: `load_label_catalogue() is load_label_catalogue()` (cached); `statuses` and `ignore_specs`
  reject item assignment (`TypeError`); `default_status` is the default entry's name.
- New `tests/config/test_label_validation_strict.py`: one `ValueError` case per new rule
  (missing `category`, unknown category, non-str `name`, non-bool `failure`, duplicate name,
  duplicate internal_id, `vscodeclaude.commands` not a list, ignore entry not a dict) and the
  shipped file passes.
- New `tests/label_data.py`: `minimal_labels_config() -> dict[str, Any]` — a fresh dict per call with
  `status-01:created` (human_action, default, `vscodeclaude.commands`), `status-02:awaiting-planning`
  (bot_pickup), `status-03:planning` (bot_busy), ignore label `blocked`, hub label `pinned` (pinned).
  Module docstring: shared label data; test packages may import it.
- Hub tests: switch every `mcp_coder.hub.core.labels` import (about 40 files, e.g.
  `tests/hub/builders.py`, `tests/hub/conftest.py`, `tests/hub/core/test_publish*.py`,
  `tests/hub/core/assess/*`, `tests/hub/core/watch/*`, `tests/hub/ui/*`). Dicts that the builder
  now rejects get the missing default/fields. `tests/hub/catalogue_config.py` already passes.
- `tests/config/test_label_config*.py`: messages for the cases that raised `KeyError` before now
  match the new `ValueError`.
- Slow / integration tests: `textual_integration` / `hub_ui_integration` groups only if `tests/hub/ui`
  tests carry them and need nothing external; otherwise none.
