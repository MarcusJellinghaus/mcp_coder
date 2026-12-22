# Step 9 — `set-status` and its help epilog on the model

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_9.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

`mcp-coder set-status` and its help text read labels through the model. The epilog is
built when the parser is configured: it stays import-light, and a failure shows the
fallback text instead of breaking the CLI.

## WHERE

- `cli/set_status_epilog.py` — `format_status_labels`, `build_set_status_epilog`.
- `cli/commands/set_status.py` — `validate_status_label` and `execute_set_status` (lines ~46, 208, 231-244).

## WHAT

```python
# cli/set_status_epilog.py
def format_status_labels(labels: LabelCatalogue) -> str: ...
def build_set_status_epilog() -> str: ...   # unchanged signature

# cli/commands/set_status.py
def validate_status_label(label: str, labels: LabelCatalogue) -> tuple[bool, str | None]: ...
```

## HOW

- `set_status_epilog.py` imports only `LabelCatalogue, load_label_catalogue` from
  `..config.label_config` (stdlib-only module, so the parser stays cheap).
- `build_set_status_epilog`: `return format_status_labels(load_label_catalogue())` inside the existing
  broad `try`; fallback text unchanged. A broken file → fallback (accepted).
- `format_status_labels`: iterate `labels.statuses.values()`; keep the "No labels configured." branch
  only if reachable — validation requires a default label, so `statuses` is never empty: remove the branch and its test.
- `set_status.py`: `labels = load_label_catalogue()` once; `valid = label in labels.statuses`;
  the local set `status_labels = {...}` becomes `all_status_names = set(labels.statuses)` (avoid shadowing
  the config function name); the no-args path prints `format_status_labels(load_label_catalogue())`.
- Remove the raw imports.

## ALGORITHM

```
infos = list(labels.statuses.values())
width = max(len(i.name) for i in infos) + 2
lines = ["Available status labels:"] + [f"  {i.name:<{width}} {i.description}" for i in infos]
return "\n".join(lines)
```

## DATA

Same text output as today for the shipped file.

## TESTS

- `tests/cli/test_set_status_epilog.py`: build the input with `catalogue_from_config(minimal_labels_config())`;
  fallback test patches `set_status_epilog.load_label_catalogue` to raise `ValueError`.
- `tests/cli/commands/test_set_status.py`, `test_set_status_execute.py`, `test_set_status_from_status.py`,
  `tests/cli/conftest.py`, `tests/cli/commands/conftest.py`: raw `labels_config` dicts and patches of
  `load_labels_config` / `get_labels_config_path` become catalogues and patches of
  `set_status.load_label_catalogue`.
- Slow / integration tests: none.
