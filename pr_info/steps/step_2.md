# Step 2 — Ignore-label sync in `define-labels` and summary line

One commit. Requires Step 1.

## Precondition

If `get_ignore_label_names` does not exist in
`src/mcp_coder/config/label_config.py`, or `ignore_labels` in
`src/mcp_coder/config/labels.json` is not a list of objects, write one line to
`pr_info/.blocked.txt` and stop.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_2.md`. Implement Step 2
> only, test first: write the tests listed below, see them fail, then change
> `define_labels.py`. Keep changes minimal (KISS); do not touch
> `calculate_label_changes` or the workflow-label create/update/delete loops.
> Run pylint, mypy and the fast pytest suite (`-n auto`, integration markers excluded)
> until all pass, run the formatter, and make exactly one commit.

## WHERE

- `src/mcp_coder/cli/commands/define_labels.py`
- `tests/cli/commands/test_define_labels_ignore.py` (new)
- `tests/cli/commands/test_define_labels_format.py`
- `tests/cli/commands/test_define_labels_execute.py`

## WHAT

```python
def calculate_ignore_label_changes(
    existing_labels: list[tuple[str, str, str]],
    ignore_labels: list[tuple[str, str, str]],
) -> dict[str, list[str]]:
    """Diff ignore labels against GitHub; names ignore case, colors ignore case and '#'."""

def apply_labels(
    project_dir: Path,
    workflow_labels: list[tuple[str, str, str]],
    dry_run: bool = False,
    *,
    ignore_labels: list[tuple[str, str, str]] | None = None,
) -> dict[str, list[str]]:
```

`_log_dry_run_changes(changes)` and `format_validation_summary(...)` keep their
signatures.

## ALGORITHM

`calculate_ignore_label_changes`:
```
on_github = {name.lower(): (name, color, desc) for name, color, desc in existing_labels}
result = {"ignore_created": [], "ignore_unchanged": [], "ignore_differs": []}
for name, color, desc in ignore_labels:
    found = on_github.get(name.lower())
    if found is None -> ignore_created; continue
    found_name, found_color, found_desc = found
    if (found_name == name                                     # exact case
        and found_color.lstrip("#").lower() == color.lstrip("#").lower()
        and found_desc == desc) -> ignore_unchanged
    else -> logger.info one line with GitHub vs labels.json values, "left unchanged"; ignore_differs
```

`apply_labels` (additions only):
```
changes = calculate_label_changes(existing_labels, workflow_labels)   # unchanged
if ignore_labels is not None: changes.update(calculate_ignore_label_changes(existing_labels, ignore_labels))
if dry_run: _log_dry_run_changes(changes); return changes              # existing early return
... existing workflow create / update / delete loops ...
ignore_map = {name: (color, description) for name, color, description in ignore_labels or []}
for name in changes.get("ignore_created", []):
    color, description = ignore_map[name]   # not target_map: it holds workflow labels only (KeyError)
    created = labels_manager.create_label(name, color, description)    # exception -> RuntimeError
    if not created: raise RuntimeError(f"Failed to create ignore label '{name}': GitHub did not create it")
    logger.info(f"Created ignore label: {name}")
```
The create-error message must not suggest a config problem (`get_labels()`
returns `[]` on non-auth errors, so every ignore label then looks missing).

`_log_dry_run_changes`: add
`if changes.get("ignore_created"): logger.info("  Would create N ignore labels: a, b")`.

`format_validation_summary`: directly after appending `labels_line`:
```
if "ignore_created" in label_changes:
    lines.append(f"  Ignore labels: Created={len(...created)}, Unchanged={len(...unchanged)}, Differs={len(...differs)}")
```
Update the `label_changes` docstring entry.

`execute_define_labels`: after building `workflow_labels`:
```
ignore_labels = [(l["name"], l["color"], l["description"]) for l in labels_config.get("ignore_labels", [])]
label_changes = apply_labels(project_dir, workflow_labels, dry_run=dry_run, ignore_labels=ignore_labels)
```
Update the module and `apply_labels` docstrings (ignore labels: create missing
only, never updated or deleted).

## DATA

`apply_labels` returns `dict[str, list[str]]`:
- always: `created`, `updated`, `deleted`, `unchanged` (workflow labels)
- when `ignore_labels` is not `None`: also `ignore_created`, `ignore_unchanged`,
  `ignore_differs` (configured-case names)

## Tests (write first)

`tests/cli/commands/test_define_labels_ignore.py` (new):
- `calculate_ignore_label_changes`, parametrised over one target
  `("wait", "fbca04", "Parked")`, expected key:
  - no GitHub labels → `ignore_created`
  - `("wait", "fbca04", "Parked")` → `ignore_unchanged`
  - `("wait", "#FBCA04", "Parked")` → `ignore_unchanged`
  - `("Wait", "fbca04", "Parked")` → `ignore_differs`
  - `("wait", "000000", "Parked")` → `ignore_differs`
  - `("wait", "fbca04", "Other")` → `ignore_differs`
- A Differs case logs one INFO line containing the label name (`caplog`).
- `apply_labels` with a patched `mcp_coder.cli.commands.define_labels.LabelsManager`
  and an explicit small `workflow_labels`. The mocked `get_labels()` returns an
  ignore label that differs from its config, e.g. `("blocked", "000000", "x")`
  (so the no-update assertion fails if the code updates it), and an obsolete
  `status-*` label (so `delete_label` is called and the order check runs):
  - creates only missing ignore labels; `update_label` / `delete_label` never get
    an ignore-label name; `get_labels` is called once; the ignore `create_label`
    call comes after the workflow `delete_label` call (check `mock.mock_calls`
    order); result has the three `ignore_*` keys.
  - `create_label` returning `{}` → `RuntimeError` matching
    `"Failed to create ignore label 'wait'"` (use `workflow_labels=[]`).
  - `dry_run=True` → no `create_label` call; result still has `ignore_created`.
  - `ignore_labels` omitted → no `ignore_*` keys.

`tests/cli/commands/test_define_labels_format.py`:
- One parametrised test asserting the exact line from `result.splitlines()`:
  `"  Ignore labels: Created=1, Unchanged=2, Differs=0"` (also all zeros with
  empty lists), and that it is the line right after `Labels synced:`.
- The 4-key dict → no line starting with `"  Ignore labels:"`.

`tests/cli/commands/test_define_labels_execute.py`:
- `execute_define_labels` with a config containing one ignore label passes
  `ignore_labels=[("wait", "fbca04", "...")]` to the patched `apply_labels`; with
  a config without the key it passes `ignore_labels=[]`.

The existing tests stay unchanged and must pass, in particular
`test_define_labels_label_changes.py` (47 creates, one `get_labels`) and the
tests patching `apply_labels` with a 4-key result.

## Done when

pylint, mypy and the fast pytest suite pass; `define_labels.py` stays within the
file-size limit (`check_file_size`).
