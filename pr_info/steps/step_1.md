# Step 1 — `promotes_to` replaces `promotable` (generated output unchanged)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` exactly. Write the tests first, then the implementation. The committed `.github/workflows/approve-command.yml` must stay byte-identical. Run format, pylint, mypy and the fast pytest set (see `.claude/CLAUDE.md`); all must pass. Make one commit.

## Goal

Replace the boolean `promotable` (target = next list entry) with explicit `promotes_to` / `promotes_to_when_blocked` fields, and add one reader, `get_promotions()`. No label is added yet, and the generated workflow doesn't change.

## WHERE

- `src/mcp_coder/config/label_config.py`
- `src/mcp_coder/config/labels.json`
- `src/mcp_coder/config/labels_schema.md`
- `src/mcp_coder/cli/commands/define_labels_actions.py`
- `src/mcp_coder/cli/gh_parsers.py` (help text line "Validate labels config (default label, promotable targets)")
- `docs/getting-started/label-setup.md` (lines ~36 and ~127, prose only, not the YAML snippets)
- `docs/architecture/architecture.md` (line ~54: "marks which labels are promotable by `/approve`")
- Tests: `tests/config/test_label_config.py`, `tests/cli/commands/test_define_labels_actions.py`, `tests/workflows/config/test_labels.json`

## WHAT

```python
# label_config.py
def get_promotions(labels_config: dict[str, Any]) -> list[tuple[str, str, str | None]]:
    """Return (current, promotes_to, promotes_to_when_blocked or None), in list order,
    for every workflow label with promotes_to."""

def _validate_promotions(labels: list[dict[str, Any]]) -> None:
    """Raise ValueError for invalid promotes_to / promotes_to_when_blocked."""
```

```python
# define_labels_actions.py
def build_promotions(labels_config: dict[str, Any]) -> list[tuple[str, str, str | None]]:
    return get_promotions(labels_config)

def generate_approve_command_yml(promotions: list[tuple[str, str, str | None]]) -> str:
    # unchanged body; loops unpack `for current, target, _ in promotions`
```

## HOW

- `validate_labels_config()` calls `_validate_promotions(labels)` in place of the old "promotable" loop. The default and length checks stay. Update the docstring's check list: items 2 and 3 become the four new rules below.
- `define_labels_actions.py` imports `get_promotions` from `mcp_coder.config.label_config`.
- `labels.json`: remove `"promotable": true` from 01, 04 and 07, and add:
  - `status-01:created`: `"promotes_to": "status-02:awaiting-planning"`
  - `status-04:plan-review`: `"promotes_to": "status-05:plan-ready"`
  - `status-07:code-review`: `"promotes_to": "status-08:ready-pr"`

  No `promotes_to_when_blocked` yet (it arrives in step 3).
- `tests/workflows/config/test_labels.json` (not validated by anything): `promotable` → `promotes_to`. 01 → `status-02:awaiting-planning`; 04 → `status-06:implementing` (any existing name in that file is fine).

## ALGORITHM (`_validate_promotions`)

```
names = {label["name"]: label for label in labels}; blocked_for_target = {}
for label: to = label.get("promotes_to"); blocked = label.get("promotes_to_when_blocked")
    if blocked is not None and to is None: raise "<id>: promotes_to_when_blocked requires promotes_to"
    for field, target in (("promotes_to", to), ("promotes_to_when_blocked", blocked)) if target is not None:
        if target not in names: raise "<id>: <field> '<target>' is not a workflow label"
        if names[target].get("failure"): raise "<id>: <field> '<target>' is a failure label"
    if to is not None: if blocked_for_target.setdefault(to, blocked) != blocked: raise "... share promotes_to '<to>' but differ in promotes_to_when_blocked"
```

A self-target (01b → 01b) is allowed; there is no rule against it.

## DATA

`get_promotions(bundled)` after this step:
`[("status-01:created", "status-02:awaiting-planning", None), ("status-04:plan-review", "status-05:plan-ready", None), ("status-07:code-review", "status-08:ready-pr", None)]`

## Docs

- `labels_schema.md`: replace the `promotable` row with:
  - `promotes_to` | string | no | Target label name of `/approve` (`/issue_approve`, the Action). Must name an existing, non-failure workflow label.
  - `promotes_to_when_blocked` | string | no | Target instead of `promotes_to` when the issue has an open native "blocked by" link. Requires `promotes_to`; may name its own label; labels sharing a `promotes_to` must share this value.

  `failure` row: "Promotable labels cannot target failure labels" → "`promotes_to` / `promotes_to_when_blocked` cannot target failure labels".
- `label-setup.md` / `architecture.md` / `gh_parsers.py`: the word `promotable` → `promotes_to` (e.g. "based on the `default` and `promotes_to` fields").

## Tests (write first)

`tests/config/test_label_config.py`:
- Add `"promotable"` to `DEPRECATED_FIELDS`.
- `test_pr_review_comments_label_definition`: `assert "promotes_to" not in label`.
- Replace `test_promotable_without_next_raises`, `test_promotable_targeting_failure_raises` and `test_valid_promotable_passes` with tests built on a small helper that makes a minimal valid config. Labels a (default) / b / c / f (`failure: true`):
  - unknown `promotes_to` target → `ValueError` match "not a workflow label"
  - unknown `promotes_to_when_blocked` target → same
  - `promotes_to` targeting f → match "failure"
  - `promotes_to_when_blocked` targeting f → match "failure"
  - `promotes_to_when_blocked` without `promotes_to` → match "requires promotes_to"
  - two labels with the same `promotes_to` but different `promotes_to_when_blocked` (one `None`) → match "differ"
  - self-target (`b: promotes_to c, promotes_to_when_blocked b`, `a: promotes_to c, promotes_to_when_blocked b`) passes
  - valid pair passes
- `get_promotions()`: returns 3-tuples in list order and `None` for a missing blocked target; a label without `promotes_to` is skipped; on the bundled config it returns the three tuples above.

`tests/cli/commands/test_define_labels_actions.py`:
- `TestBuildPromotions`: built from `promotes_to` fields, independent of order (a target listed before its source still works). The blocked target is carried. Empty when no label has `promotes_to`. Drop `test_last_label_promotable_ignored`.
- `_generated_workflows()` and `TestGenerateApproveCommandYml`: promotions become 3-tuples (`(..., ..., None)`).
- `TestWriteGithubActions._make_config`: `"promotes_to": "status-02:awaiting-planning"` in place of `promotable`.
- `TestGeneratedWorkflowsConsistency` must pass unchanged. If it fails, the generator output changed — fix the code, not the committed file.
