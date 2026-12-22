# Step 13 — Delete the old helpers; guard test

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_13.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

Only the model is left. The file reader becomes private, the remaining raw helpers are
deleted without wrappers, and a guard test fails when code outside `config/` reads the
raw data again.

## Precondition

A search for `load_labels_config`, `get_labels_config_path`, `build_label_lookups`,
`get_label_attention`, `get_favourite_label_names` under `src/` and `tools/` finds nothing
outside `src/mcp_coder/config/`. If it finds a hit, write one line naming the file to
`pr_info/.blocked.txt` and stop.

## WHERE

- `config/label_config.py`:
  - delete `LabelLookups`, `build_label_lookups`, `get_label_attention`,
    `get_labels_config_path`, `load_labels_config`, and any other raw helper left without a caller
    (`get_favourite_label_names` is already gone in step 10);
  - add private `_read_labels_file(source: Path | Traversable) -> dict[str, Any]` (body of today's
    `load_labels_config`); `load_label_catalogue` calls it with `resources.files("mcp_coder.config") / "labels.json"`;
  - module docstring: describe the model, the accessor and the builder (drop the `load_labels_config` example).
- `config/__init__.py` docstring if it names the old helpers.
- `tests/conftest.py` — delete the `labels_config_path` fixture.
- `tests/docs/test_workflow_matrix.py` — `_labels()` uses `load_label_catalogue().statuses.values()`
  (attribute access instead of dict keys) instead of opening the file.
- `vulture_whitelist.py` — remove entries for fixtures that no longer exist
  (`mock_labels_config`, `mock_label_config`, `fixture_labels_config`, `fixture_ignore_labels` — check each).
- New `tests/config/test_no_raw_label_reads.py`.

## WHAT

```python
# tests/config/test_no_raw_label_reads.py
def test_no_raw_label_reads(path: Path) -> None:   # parametrized over every scanned *.py file
    """No file outside config reads labels.json or the private reader."""
```

## HOW

- Scan `src/**/*.py` except `src/mcp_coder/config/`, `tools/**/*.py`, `tests/**/*.py` except `tests/config/`.
  Locate the repo root like `tests/cli/commands/verify/test_no_patch_targets.py` does.
- Parse with `ast`; collect docstring nodes (`ast.get_docstring` positions: first `Expr` of module/class/function) and skip them.
- Violations, reported as `file:line: reason`:
  1. `ImportFrom` whose module ends with `config.label_config` and imports a name starting with `_` or
     `validate_labels_config`;
  2. `Attribute` access `label_config.<name>` with such a name;
  3. a string constant equal to `"labels.json"` or ending with `/labels.json` (path building / opening);
  4. a string constant containing `label_config._` or `label_config.validate_labels_config` (patch targets);
  5. in `src/` (outside `config/`) and `tools/`: any use of `catalogue_from_config` — an imported name
     (`ImportFrom`), a `Name` or an `Attribute` access `label_config.catalogue_from_config`. Production code gets
     the model only from `load_label_catalogue()`; the builder is for `tests/` and `config/`.
- Tests may still call `catalogue_from_config(...)` and `load_label_catalogue()` (public API).
- Messages in f-strings such as `"...; labels.json: '...'"` (define-labels sync) don't match rule 3.

## ALGORITHM

```
for file in scanned files:
    tree = ast.parse(text); docstrings = ids of docstring Constant nodes
    for node in ast.walk(tree):
        check rules 1-4 on ImportFrom / Attribute / Constant(str, not docstring)
        if file is under src/ or tools/: check rule 5 on ImportFrom / Name / Attribute
assert not violations, "\n".join(violations)
```

## DATA

Violations: `list[str]`.

## TESTS

- The guard itself; plus a small unit test feeding it a snippet per rule (true positive) and a docstring
  mentioning `labels.json` (no hit), so the scanner can't silently pass. Rule 5: a `src/` snippet calling
  `catalogue_from_config` is a hit; the same snippet as a `tests/` file is not.
- `tests/config/test_label_config*.py`, `test_label_config_bundled.py`: replace `load_labels_config(path)` /
  `get_labels_config_path()` with `_read_labels_file(path)` (allowed in `tests/config`) or `load_label_catalogue()`;
  keep the missing-file (`FileNotFoundError`) and invalid-JSON (`json.JSONDecodeError`) cases.
- `tests/config/test_hub_labels.py` (not matched by the `test_label_config*.py` glob): its
  `load_labels_config(get_labels_config_path())` read of the shipped file becomes `load_label_catalogue()`
  or `_read_labels_file(...)`.
- `tests/docs/test_workflow_matrix.py` as above.
- Full unit suite once at the end of this step.
- Slow / integration tests: none.
