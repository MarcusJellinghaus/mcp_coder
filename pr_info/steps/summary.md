# Summary — #1984 one typed label model as the only way to read `labels.json`

Paths are relative to `src/mcp_coder/` unless they start with a top-level folder.

## Goal

One typed, read-only, in-memory model of `labels.json` in `config/label_config.py`,
loaded once per process, used by every reader. No code outside `config/` sees the
file or its raw dicts. Every label rule exists once. No change to `labels.json`;
the only intended behaviour changes: the file is read once per process, and a file
that breaks a rule fails to load as a whole (`ValueError`).

## Architectural / design changes

### Before

- `hub/core/labels.py` holds the typed model (`StatusInfo`, `LabelCatalogue`); code
  outside the hub can't use it.
- `config/label_config.py` hands out raw dicts (`load_labels_config`) and lookup
  dicts (`build_label_lookups`, `get_promotions`, `get_ignore_label_names`, …).
- About 25 modules read raw dicts (`label["category"] == "bot_pickup"`), parse the
  file again on every call, and repeat the same filters. The `status-` prefix check
  is written in about 12 places.

### After

`config/label_config.py` is the single owner of `labels.json` (still the lowest layer:
imports only the standard library and `config.workflow_mapping`):

| Part | What |
|---|---|
| Status-label rule | `is_status_label(name)`, `status_labels(names)`, `non_status_labels(names)` — the only `status-` prefix check. "Is this a status label" stays a different question from "is this label defined in `labels.json`" (`catalogue.status(name)`). |
| Types | `Category`, `AttentionLevel` literals; `BOT_CATEGORIES`; frozen dataclasses `StatusInfo`, `VSCodeClaude`, `IgnoreLabel`, `HubLabel`, `LabelCatalogue`. Mappings are `MappingProxyType`, sequences are tuples. |
| Builder | `catalogue_from_config(config: Mapping[str, Any]) -> LabelCatalogue` — public; validates strictly first (`ValueError`, never `KeyError`), then builds. Tests use it with their own dicts. |
| Accessor | `load_label_catalogue() -> LabelCatalogue`, `@functools.cache`: reads the bundled file once per process. The only way production code gets labels. Name kept from the hub so existing patch targets keep working. |
| Private | `_read_labels_file(source)` (replaces `get_labels_config_path` + `load_labels_config`; only `load_label_catalogue` and `tests/config` call it). `validate_labels_config` stays importable for `tests/config` only. Errors: missing file → `FileNotFoundError`, bad JSON → `json.JSONDecodeError` (a `ValueError`), rule break → `ValueError`. `define-labels` keeps its two messages by catching the first two. |

`LabelCatalogue` answers the common questions once:

| Member | Replaces |
|---|---|
| `statuses: Mapping[str, StatusInfo]` (file order); `statuses[name]` = must-exist lookup | `all_names`, raw `workflow_labels` loops |
| `status(name) -> StatusInfo \| None` | `name_to_category`, `name_to_id`, `label_category`, `get_status_internal_id` |
| `by_id(internal_id) -> StatusInfo` (`KeyError` when unknown) | `id_to_name`, `workflow_label_names()`, `busy_label_name` lookups |
| `default_status: str` | three "find the default label" loops |
| `only_label_in(category, labels) -> str \| None` | bot-pickup / human-action sets and the "exactly one" filter (coordinator ×2, park, vscodeclaude) |
| `promotions() -> tuple[Promotion, ...]` | `get_promotions`, `build_promotions` |
| `ignore_labels: tuple[IgnoreLabel, ...]` (file order) | `get_ignore_label_names`, `get_ignore_label_specs`, `ignore_specs` |
| `ignore_label(name) -> IgnoreLabel \| None` (ignores case, `lower()`) | `ignore_labels_by_name`, lower-cased ignore sets |
| `ignore_labels_on(labels) -> tuple[str, ...]` (issue order, as written) | the matching inside `ignore_reasons`, `get_matching_ignore_label` |
| `has_epic_label(labels) -> bool` | `get_epic_label_names`, `epic_run._is_epic` |
| `ignore_status_label(labels)` (file order) | unchanged |
| `favourite_labels` (casefolded), `hub_labels: tuple[HubLabel, ...]` | `get_favourite_label_names`, raw `hub_labels` loop |

`StatusInfo` gains `promotes_to`, `promotes_to_when_blocked`, `stale_timeout_minutes`,
`vscodeclaude: VSCodeClaude | None`; `category` becomes required.
`commands` and `session_eligible` become properties derived from `vscodeclaude`.
`step` stays derived (first command, else `STEP_OF_LABEL`).

### Rules kept on purpose

- `ignore_reasons` stays in `workflow_utils` (it also knows blockers) and now takes the
  catalogue: `ignore_reasons(label_names, blocked, catalogue)`; its label matching is
  `catalogue.ignore_labels_on`.
- Ignore labels compare with `lower()`, favourites with `casefold()`.
- `ignore_reasons` returns issue order, `ignore_status_label` file order.
- Hard-coded names (`WORKFLOW_MAPPING`, `PRIORITY_ORDER`, `PR_CREATED_LABEL`) stay;
  a test checks them against the model.
- The hub's lenient loading (unknown category → `None`, unknown attention logged) is removed.
- `vscodeclaude.color` is validated (string) and documented, but not stored: no code reads it,
  and a field without a user fails vulture. Likewise no field lands before its first user.
- Lookups scan the small tuples/mappings instead of keeping extra index fields
  (`by_id`, `ignore_label`): about 55 workflow labels, 3 ignore labels.

### Testing approach

- Tests needing only the shipped labels call `load_label_catalogue()` and patch nothing.
- Tests with their own data patch `load_label_catalogue` **in the consuming module**
  with `lambda: catalogue_from_config(data)`; never the reader below the cache, so the
  cache only ever holds the shipped file and nothing leaks between tests.
- Shared data helper `tests/label_data.py` (`minimal_labels_config()`), directly under
  `tests/` because test packages may not import each other. `tests/hub/catalogue_config.py`
  stays the hub's own data.
- Guard test `tests/config/test_no_raw_label_reads.py` (AST scan of `src/`, `tools/`,
  `tests/`; `src/mcp_coder/config/` and `tests/config/` exempt). It also flags any use of
  `catalogue_from_config` in `src/` (outside `config/`) or `tools/`: production code gets the model only
  from `load_label_catalogue()`.

## Files

### Created

- `tests/label_data.py` — shared minimal valid config (step 3)
- `tests/config/test_status_labels.py` — status-prefix rule (step 1)
- `tests/config/test_label_catalogue.py` — model, builder, accessor (step 2, moved from `tests/hub/core/test_labels.py`)
- `tests/config/test_label_validation_strict.py` — new validation rules (step 3)
- `tests/config/test_label_names_match.py` — hard-coded names vs. model (step 14)
- `tests/config/test_no_raw_label_reads.py` — guard (step 13)

### Deleted

- `hub/core/labels.py` (step 2), `hub/core/actions/labels.py` (step 6)
- `tests/hub/core/test_labels.py` (moved, step 2)

### Modified

- `config/label_config.py` (steps 1–13), `config/labels_schema.md`, `config/__init__.py` docstring
- `jenkins_operations/console_log.py` (step 1: `status_labels` moves to config)
- `workflow_utils/issue_helpers.py`, `workflow_utils/label_transitions.py`
- `services/branch_info.py`, `services/issue_timeline/timeline.py`
- `hub/core/`: `dependency_chart.py`, `legend.py`, `links.py`, `links_work_order.py`, `model.py`,
  `publish.py`, `settings_ui.py`, `filters.py`, `actions/{dependency_chart,extra_labels,hand_to_bot,merge}.py`,
  `assess/{base,status,next_action,whose_turn,hold,priority,pr_cell,awaiting_blocker}.py`,
  `cycles/{launch_bot,launch_bot_records}.py`, `rows/{basic,extra_labels}.py`,
  `sources/{pr_health,build_refresh}.py`, `watch/{base,epic,epic_run,epic_watch,labels,run,step,checks}.py`;
  `hub/ui/{chart_dialog,legend}.py`
- `workflows/coordinator/{core,park,cycle,issue_stats}.py`
- `workflows/analyse_issue/{approval,definition,steps}.py`, `workflows/pr_health/checks.py`
- `workflows/vscodeclaude/{config,issues,assessment,session_restart,eligible_launch,helpers,startup_script,status,status_file,workspace,__init__}.py`
- `cli/set_status_epilog.py`, `cli/commands/{set_status,define_labels,define_labels_actions,define_labels_validation,define_labels_sync}.py`
- `icoder/ui/widgets/branch_info_bar.py`
- Tests of every module above (listed per step), `tests/conftest.py` (fixture removed),
  `tests/docs/test_workflow_matrix.py`, `tests/workflows/vscodeclaude/test_types.py`,
  `vulture_whitelist.py` (stale fixture names)
- Docs: `docs/hub/{data-model,architecture,watch-contract}.md`,
  `docs/hub/data-inventory/{status-label,holds,hub-memory-and-settings,jenkins,row-view}.md`

## Steps

1. `status-` prefix rule in `config`
2. Pure move of the typed model into `config` (`move_symbol`); hub switched; `hub/core/labels.py` deleted
3. Strict validation, cached accessor, read-only mappings, required `category`, `default_status: str`; lenient handling removed
4. Ignore-label matching through the model (`ignore_reasons` takes the catalogue)
5. Lookups by id and promotions: `label_transitions`, `analyse_issue`, `pr_health/checks`
6. Hub raw readers and the bot-category pair
7. Coordinator: `only_label_in`, `core`, `park`, `cycle`, `issue_stats`
8. vscodeclaude: nested `VSCodeClaude` object
9. `set-status` and its epilog
10. `define-labels`
11. iCoder branch info bar
12. Issue timeline categories
13. Delete the old helpers; guard test
14. Hard-coded label names match the model
15. Docs

## Constraints to keep in every step

- A new field or method lands together with its first user.
- `workflows/coordinator/cycle.py` must not grow (file limit 750 lines); `config/label_config.py` stays under 750.
- Tests patch the accessor in the consuming module, never the reader.
- Accepted reactions to a broken file (decision 7): `branch_info_bar` shows no colours;
  `label_transitions` returns `False`; `pr_health/checks` warns and skips; the set-status
  epilog shows its fallback; hub publish fails; `launch_bot` catches the error;
  vscodeclaude treats it as a cache error.
