# Step 2 — Label catalogue reads `attention`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Step 1 must be done (`get_label_attention` exists in
> `mcp_coder.config.label_config`); if it is missing, write one line to
> `pr_info/.blocked.txt` and stop. TDD: tests first. Run pylint, mypy, ruff,
> vulture and the fast pytest run; all must pass. Format with
> `run_format_code`. One commit: "feat(hub): label catalogue reads attention".

## WHERE

- `src/mcp_coder/hub/core/labels.py`
- `tests/hub/core/test_labels.py`

## WHAT

```python
AttentionLevel = Literal["yellow", "red", "dark_red"]
_ATTENTION_LEVELS: frozenset[str] = frozenset({"yellow", "red", "dark_red"})
_logged_attention: set[str] = set()   # local de-dup; labels.py cannot import warn_once

@dataclass(frozen=True)
class StatusInfo:
    ...                                   # existing fields unchanged
    attention: AttentionLevel | None = None   # new, last, with default

def _attention(value: str | None) -> AttentionLevel | None:
    """Return the level; an unknown value is logged once per value and read as None."""
```

## HOW

- `catalogue_from_config` builds `levels = get_label_attention(dict(config))`
  once and passes `levels.get(internal_id)` into `_status_info(entry, level)`
  (add the parameter), which stores `_attention(level)`.
- `logger = logging.getLogger(__name__)`; the log is a WARNING
  `"labels.json: unknown attention %r, ignored"`; never raises.
- Keep the module a leaf: no imports from `hub.core`. Keep the string
  literal (not `Attention`, which lives in `model.py` and imports `labels.py`).

## ALGORITHM

```
def _attention(value):
    if value is None or value in _ATTENTION_LEVELS: return value
    if value not in _logged_attention:
        _logged_attention.add(value); logger.warning(...)
    return None
```

## DATA

- `catalogue.status("status-71:merge-conflict").attention == "yellow"` for the
  bundled file; `None` for labels without the field or with an unknown value.

## Tests (`tests/hub/core/test_labels.py`)

- A config entry with `"attention": "red"` → `StatusInfo.attention == "red"`;
  an entry without it → `None`.
- Unknown value `"orange"` → `None`, no exception; with `caplog`, building the
  catalogue twice logs the value once (clear `_logged_attention` in the test
  via `monkeypatch.setattr(labels, "_logged_attention", set())`).
- Bundled catalogue: `status-99f:merge-failed` is `"dark_red"`,
  `status-10:pr-created` is `None`.
