# Step 1 — Label data: `hub_labels` section, validator, accessor, catalogue

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
Implement step 1 only: write the tests first, then the code, then run the checks
listed in the summary until all pass. This step is exactly one commit.

## Precondition
Run `mcp__mcp-tools-py__run_pytest_check(extra_args=["-n", "auto", "-rs", "tests/hub/ui/test_qt_smoke.py"], markers=["hub_ui_integration"])`.
If no test is collected or every test is skipped, write one line to
`pr_info/.blocked.txt` (e.g. `hub_ui_integration smoke test does not run`) and stop.

## WHERE
- `src/mcp_coder/config/labels.json`
- `src/mcp_coder/config/label_config.py`
- `src/mcp_coder/config/labels_schema.md`
- `src/mcp_coder/hub/core/labels.py`
- Tests: new `tests/config/test_hub_labels.py`; `tests/hub/core/test_labels.py`

## WHAT
`labels.json` — new top-level section after `ignore_labels`:
```json
"hub_labels": [
  {
    "name": "favourite",
    "color": "fbca04",
    "description": "Always listed in the hub's Favourites group; no workflow effect.",
    "favourite": true
  }
]
```
(Pick any colour; description ≤ 100 chars.)

`label_config.py`:
```python
def _validate_ignore_labels(
    ignore_labels: list[dict[str, Any]],
    kind: str = "Ignore label",
    flag: str = "epic",
) -> None: ...
def get_favourite_label_names(labels_config: dict[str, Any]) -> list[str]: ...
```
- Generalise the existing private validator: messages use `kind`
  (`f"{kind} {ref} is missing: …"`, `f"{kind} {ref} {flag} must be true or false"`,
  `f"Duplicate {kind.lower()} name '…' (case-insensitive)"`). Existing ignore-label
  messages stay byte-identical.
- `validate_labels_config` also calls
  `_validate_ignore_labels(labels_config.get("hub_labels", []), "Hub label", "favourite")`;
  add item 12 to its docstring list ("Hub labels: same checks, flag `favourite`").
  A missing `hub_labels` key is valid.
- `get_favourite_label_names`: names of `hub_labels` entries with
  `"favourite": true`, configured case, file order; `[]` when absent.

`hub/core/labels.py`:
```python
@dataclass(frozen=True)
class LabelCatalogue:
    statuses: Mapping[str, StatusInfo]
    default_status: str | None
    ignore_labels: tuple[str, ...] = ()
    favourite_labels: frozenset[str] = frozenset()   # casefolded
```
`catalogue_from_config` fills it:
`frozenset(n.casefold() for n in get_favourite_label_names(dict(config)))`.

`labels_schema.md`: top-level structure lists `hub_labels`; new section
"Hub-label fields": display markers for the hub, not workflow / ignore labels;
`define-labels` creates them when missing and never changes an existing one.
Table: `name` (yes, unique ignoring case, ≤ 50), `color` (yes), `description`
(yes, ≤ 100), `favourite` (bool, no: issues carrying it are always listed in the
hub's Favourites group).

## ALGORITHM
```
validate_labels_config(config):
    ... existing checks ...
    _validate_ignore_labels(config.get("ignore_labels", []))
    _validate_ignore_labels(config.get("hub_labels", []), "Hub label", "favourite")
```

## DATA
- `get_favourite_label_names(bundled) == ["favourite"]`
- `make_catalogue()`-style catalogues without `hub_labels` → `favourite_labels == frozenset()`

## Tests (write first)
`tests/config/test_hub_labels.py`:
- bundled `labels.json` validates and `get_favourite_label_names` returns `["favourite"]`.
- missing `hub_labels` key → valid, accessor returns `[]`.
- hub label missing `color` → `ValueError` matching `Hub label 'x' is missing: color`.
- `"favourite": "yes"` → `ValueError` matching `favourite must be true or false`.
- name > 50 chars, description > 100 chars → `ValueError`.
- duplicate names differing in case → `ValueError` matching `Duplicate hub label name`.
- entry without `favourite` is not returned by the accessor.

`tests/hub/core/test_labels.py`: `catalogue_from_config` with
`hub_labels: [{"name": "Favourite", …, "favourite": true}]` →
`favourite_labels == frozenset({"favourite"})`; without the key → empty.
