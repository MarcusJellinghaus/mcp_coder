# Step 1 — Config: `ignore_status` flag on ignore labels

## LLM prompt
Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md`: add the
`ignore_status` ignore-label flag to the label config (dataclass field, accessor,
validation, bundled `labels.json`, test fixture, schema docs). Tests first, then code.
One commit.

## WHERE
- `src/mcp_coder/config/label_config.py`
- `src/mcp_coder/config/labels.json`
- `src/mcp_coder/config/labels_schema.md`
- `docs/getting-started/label-setup.md` (ignore-label table, around line 43)
- `tests/config/test_label_config_ignore.py`
- `tests/hub/catalogue_config.py`, `tests/hub/builders.py` (`make_catalogue` docstring)

## WHAT
```python
@dataclass(frozen=True)
class IgnoreLabel:
    name: str
    color: str
    description: str
    epic: bool = False
    ignore_status: bool = False

def get_ignore_status_label_names(labels_config: dict[str, Any]) -> list[str]:
    """Return names of ignore labels with ``"ignore_status": true``, in file order."""

def _validate_label_list(
    labels: list[dict[str, Any]],
    kind: str = "Ignore label",
    flags: tuple[str, ...] = ("epic", "ignore_status"),
) -> None: ...
```

## HOW
- `get_ignore_label_specs` fills `ignore_status=label.get("ignore_status", False)`.
- `validate_labels_config`: hub labels call `_validate_label_list(..., "Hub label", ("favourite",))`.
- Reject the key elsewhere: in `validate_labels_config`, a workflow label with key
  `ignore_status` → `ValueError(f"Label '<internal_id>': ignore_status is only valid on ignore labels")`;
  in `_validate_label_list`, when `"ignore_status"` is not in `flags` and the entry has it →
  `ValueError(f"{kind} {ref}: ignore_status is only valid on ignore labels")`.
- Add the two new checks to the numbered docstring list of `validate_labels_config`.
- `labels.json`: `"ignore_status": true` on `Overview` and `Epic`; not on `blocked`, `wait`.
- `tests/hub/catalogue_config.py`: `Epic` gets `"ignore_status": True` (not `Overview`);
  update the `make_catalogue` docstring.
- `labels_schema.md`: add `ignore_status` to the example line and a table row:
  `| ignore_status | bool | no | The issue's status-* label is ignored: never shown, never acted on, never removed (Epic, Overview). |`
- `label-setup.md` ignore-label table: note on `Overview` / `Epic` that their status label is ignored.

## ALGORITHM
```
for each flag in flags: value must be bool else ValueError("... <flag> must be true or false")
if "ignore_status" not in flags and "ignore_status" in label: ValueError
for workflow label: if "ignore_status" in label: ValueError
get_ignore_status_label_names = [s.name for s in get_ignore_label_specs(cfg) if s.ignore_status]
```

## DATA
- `get_ignore_status_label_names(bundled)` → `["Overview", "Epic"]`.

## Tests (write first)
- bundled config validates; accessor returns `["Overview", "Epic"]`; `blocked`/`wait` specs have `ignore_status is False`.
- non-bool `ignore_status` on an ignore label → `ValueError`.
- `ignore_status` on a workflow label → `ValueError`; on a hub label → `ValueError`.
- accessor returns `[]` when `ignore_labels` is absent (add to the existing parametrized absent-key test).
