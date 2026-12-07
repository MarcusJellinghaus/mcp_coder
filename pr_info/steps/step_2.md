# Step 2 — `define-labels` creates hub labels (create-only)

## LLM prompt
Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`).
Implement step 2 only: write the tests first, then the code, then run the checks
listed in the summary until all pass. This step is exactly one commit.

## WHERE
- `src/mcp_coder/cli/commands/define_labels.py` (~748 lines: **no net new lines**)
- Tests: `tests/cli/commands/test_define_labels_execute.py`,
  `tests/cli/commands/test_define_labels_format.py`,
  `tests/cli/commands/test_define_labels_ignore.py`
- Docs: `docs/cli-reference.md` (≈ line 658), `docs/getting-started/label-setup.md`
  (≈ lines 57 and 117)

## WHAT
No new functions. `apply_labels(..., ignore_labels=...)` and
`calculate_ignore_label_changes` already implement create-only sync (create
when missing, log differences, never update or delete). Reuse them for
`hub_labels`:

1. `execute_define_labels` builds the create-only list from both sections:
   ```python
   ignore_labels = [
       (label["name"], label["color"], label["description"])
       for section in ("ignore_labels", "hub_labels")
       for label in labels_config.get(section, [])
   ]
   ```
2. Neutral wording (the list now holds more than ignore labels):
   - `"Ignore label '{name}' differs on GitHub …"` → `"Label '{name}' differs on GitHub …"`
   - `"Created ignore label: {name}"` → `"Created label: {name}"`
   - `"Failed to create ignore label '…'"` → `"Failed to create label '…'"`
   - dry run `"Would create N ignore labels: …"` → `"Would create N create-only labels: …"`
   - summary line `"  Ignore labels: Created=…"` → `"  Create-only labels: Created=…"`
   - Docstrings: "ignore labels" → "create-only labels (ignore + hub labels)" where they
     describe this path. Result dict keys (`ignore_created`, …) stay unchanged.

Workflow-label deletion only touches `status-*` names, so `favourite` is never deleted.

## ALGORITHM
```
create_only = ignore_labels + hub_labels  (as (name, color, description))
changes.update(calculate_ignore_label_changes(existing, create_only))
for name in changes["ignore_created"]: create_label(name, color, description)
differing labels: logged, left unchanged
```

## DATA
Unchanged: `apply_labels` returns `created/updated/deleted/unchanged` plus
`ignore_created/ignore_unchanged/ignore_differs`.

## Tests (write first)
- `test_define_labels_execute.py`: extend the test "Ignore labels from config reach
  apply_labels as tuples" (≈ line 384): a config with `hub_labels` → the
  `favourite` tuple is in the `ignore_labels` keyword after the ignore labels.
- Existing-label case: GitHub already has `favourite` with another colour →
  listed in `ignore_differs`, `update_label` not called, `create_label` not called.
- Missing on GitHub → `create_label("favourite", …)` called once.
- Update the expected summary strings (`"Create-only labels: Created=…"`) in
  `test_define_labels_execute.py` (≈ line 475) and `test_define_labels_format.py`
  (lines ≈ 20–87).
- `test_define_labels_ignore.py` (≈ line 123): change the `pytest.raises` match
  `"Failed to create ignore label 'wait'"` → `"Failed to create label 'wait'"`.
- Docs: in `docs/cli-reference.md` (≈ line 658) and
  `docs/getting-started/label-setup.md` (≈ line 117) change the sample summary line
  `Ignore labels: Created=N, Unchanged=N, Differs=N` →
  `Create-only labels: Created=N, Unchanged=N, Differs=N`. In
  `docs/getting-started/label-setup.md` (≈ line 57) say that create-only sync covers
  ignore labels and the `hub_labels` entries (e.g. `favourite`): `define-labels`
  creates the missing ones and never updates or deletes an existing one.
- Confirm with `mcp__mcp-workspace__check_file_size` that `define_labels.py` did
  not grow.
