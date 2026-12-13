# Step 1 — Remove the relations plumbing (`↳`)

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`)
of issue #1818. Delete the sub-issue relation (`↳`) and everything that carries it,
update the tests that pin it, and adjust the two doc rows named below. One commit.

## WHERE

- Delete `src/mcp_coder/hub/core/assess/relations.py`
- Delete `tests/hub/core/assess/test_relations.py`
- `src/mcp_coder/hub/core/assess/__init__.py`
- `src/mcp_coder/hub/core/render.py`
- `src/mcp_coder/hub/core/model.py` (`RowView`)
- `src/mcp_coder/hub/ui/tree_model.py` (`_shows_relations`, `_row_data`)
- Tests: `tests/hub/core/test_render.py`, `tests/hub/core/assess/test_contributors.py`,
  `tests/hub/ui/test_tree_model.py`, `tests/hub/ui/test_tree_model_roles.py`,
  `tests/hub/ui/test_tree_model_apply.py`
- Docs: `docs/hub/data-model.md` §4.10 (`relation_prefix`, `relation_lines` row and the
  `compare=False` sentence), `docs/hub/architecture.md` U1 row ("and the relation
  prefix and tooltip lines")

## WHAT

- `assess/__init__.py`: drop the `RelationsContributor` import and its `CONTRIBUTORS` entry.
- `render.py`: drop `relation_parts`, the `RELATIONS` import, its `__all__` entry;
  `make_finisher.finish` becomes
  `dataclasses.replace(row, dimmed=dimmed, render=render_values(row, fixed, dimmed))`;
  docstring: "sets ``dimmed`` and ``render``".
- `model.py`: remove `RowView.relation_prefix` / `relation_lines`; the docstring says
  only ``render`` is set by the render stage and takes no part in equality.
- `tree_model.py`: delete `_shows_relations`; `_row_data` returns `spec.tooltip(row)` for
  tooltips and `values.text` for display. Drop the `parent_group` parameter if it is
  then unused (and its argument in `data()`).

## Tests (first)

- `test_render.py`: delete the `relation_parts` tests and the finisher's relation
  asserts; keep a finisher test asserting `dimmed` and `render`.
- `test_contributors.py`: drop the `RelationsContributor` import / assert and shift the
  later `CONTRIBUTORS[i]` indexes down by one.
- `test_tree_model.py`, `test_tree_model_roles.py`: delete the tests building a
  `RELATIONS` cell; add (or keep) one assert that a group child's Title cell shows the
  plain render text and no `↳`.
- `test_tree_model_apply.py`: remove the `values.pop("relation_prefix")` /
  `values.pop("relation_lines")` lines.

Verification: the unit filter excludes `hub_ui_integration`, so also run the changed
hub/ui test files (`tests/hub/ui/test_tree_model.py`, `test_tree_model_roles.py`,
`test_tree_model_apply.py`) with `markers=["hub_ui_integration"]` and the file paths
in `extra_args`.

## DATA

`RowView` loses two fields; `make_finisher` returns rows with `dimmed` and `render` set.
No behaviour change apart from Title cells / tooltips without `↳`.
