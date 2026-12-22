# Step 11 — Issue timeline categories from the model

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_11.md`.
> Write the tests first, then the code. One commit: tests, implementation, checks green.

## Goal

The issue timeline stops keeping its own cached name → category lookup.

## WHERE

- `services/issue_timeline/timeline.py` — delete `_categories` (lines ~190-202) and the raw imports;
  `label_category` reads the model; module docstring line "The only file read is the bundled
  `labels.json`, cached in-process." → "Label categories come from the label catalogue."

## WHAT

```python
def label_category(label: str | None) -> Category | None:
    """Return the label's category; None for no label or an unknown one."""
```

## HOW

- `from mcp_coder.config.label_config import Category, load_label_catalogue`.
- `_role` and the two `label_category(...) == "bot_busy"` sites keep calling `label_category`.
- Remove `import functools` if unused.

## ALGORITHM

```
if label is None: return None
info = load_label_catalogue().status(label)
return info.category if info is not None else None
```

## DATA

`Category | None` (was `str | None`; same values).

## TESTS

- `tests/services/issue_timeline/` tests that patch `_categories` or the raw loader: patch
  `timeline.load_label_catalogue` instead, or use the shipped labels. Find them with a search for
  `_categories` and `label_category` under `tests/services`.
- Slow / integration tests: none.
