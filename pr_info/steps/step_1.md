# Step 1 — Label config: `favourite` → `pinned`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
only. Write the tests first, then the change. Keep identifiers as they are
(`get_favourite_label_names`, `favourite_labels`); only the JSON flag, the
label name and its description change. One commit.

## WHERE

- `src/mcp_coder/config/labels.json` — `hub_labels` entry
- `src/mcp_coder/config/label_config.py` — validator flag, docstrings, accessor
- `src/mcp_coder/config/labels_schema.md` — `hub_labels` schema line and flag row
- `src/mcp_coder/hub/core/labels.py` — comment above `favourite_labels` (line ~66)
- Tests: `tests/config/test_hub_labels.py`, `tests/hub/core/test_labels.py`,
  `tests/cli/commands/test_define_labels_execute.py`, and the tests that
  publish with the bundled catalogue and put the label on an issue:
  `tests/hub/core/test_publish.py` (~line 323),
  `tests/hub/core/test_publish_column_filters.py` (~line 138),
  `tests/hub/core/test_publish_favourites.py` (~lines 145, 168, 170)

## WHAT

`labels.json` `hub_labels`:

```json
{
  "name": "pinned",
  "color": "fbca04",
  "description": "Listed in the hub even when not active; shown in the Pinned & starred group when it is on",
  "pinned": true
}
```

`label_config.py`:

- `validate_labels_config`: `_validate_label_list(labels_config.get("hub_labels", []), "Hub label", "pinned")`; docstring item 12 says flag ``pinned``.
- `_validate_label_list` docstring: `hub_labels` (flag ``pinned``).
- `get_favourite_label_names(labels_config: dict[str, Any]) -> list[str]` — signature unchanged; filters on `label.get("pinned", False) is True`; docstring says ``"pinned": true``.

`labels_schema.md`: `"pinned": ...` in the schema sketch; flag row
`| \`pinned\` | bool | no | Issues carrying it are listed in the hub even when not active, in the Pinned & starred group when it is on. |`

## Tests first

- `tests/config/test_hub_labels.py`:
  - bundled config validates and `get_favourite_label_names(config) == ["pinned"]`;
    assert the bundled entry's description equals the string above.
  - invalid-flag case uses `"pinned": "yes"` and matches `r"Hub label 'x' pinned must be true or false"`.
  - other cases and the accessor test use the `pinned` flag (`"favourite": True` → `"pinned": True`).
  - add: an entry with only `"favourite": true` is not returned by the accessor.
- `tests/hub/core/test_labels.py`: config entry uses `"pinned": True`; expected `favourite_labels` holds that entry's name.
- `tests/cli/commands/test_define_labels_execute.py`: hub-label test data `favourite` → `pinned` (name and flag, incl. `create_label` expectations and test names / docstrings mentioning favourite).
- Publish tests above: issue label `"favourite"` → `"pinned"` (the bundled catalogue now pins `pinned`).

## ALGORITHM

```
accessor: [label["name"] for label in hub_labels if label.get("pinned", False) is True]
validator: _validate_label_list(hub_labels, "Hub label", flag="pinned")
```

## DATA

`get_favourite_label_names` → `list[str]`, file order, configured case
(bundled: `["pinned"]`). `LabelCatalogue.favourite_labels` → `frozenset({"pinned"})`.
