# Step 3 — JSON serialiser `timeline_json`

## LLM prompt

> Read `pr_info/steps/summary.md` (design change 4), then implement
> `pr_info/steps/step_3.md`: add `timeline_json` and its recursive converter to
> `src/mcp_coder/services/issue_timeline/render.py`. Tests first, then code.
> Leave the table and text renderers unchanged. One commit.

## WHERE

- `src/mcp_coder/services/issue_timeline/render.py`
- `tests/services/issue_timeline/test_render.py`

## WHAT

```python
def _to_json(value: object) -> object:
    """Return ``value`` as JSON-ready data; dataclasses carry their type as ``kind``."""


def timeline_json(timeline: IssueTimeline) -> str:
    """Return ``timeline`` as compact JSON: every field, times in UTC, durations in seconds."""
    return json.dumps(_to_json(timeline))
```

## HOW

- Imports: `dataclasses`, `json`, `UTC` (from `datetime`).
- Update the module docstring: renderers for table rows, plain text and JSON;
  text in local time, JSON in UTC.
- Generic over `dataclasses.fields`: row types added later (#1835 / #1836)
  serialise without change, provided none of their fields is named `kind`
  (see the next bullet). Not `dataclasses.asdict` (it cannot add `kind`
  and fails on `timedelta`).
- **`kind` is reserved.** A dataclass with a field named `kind` would
  overwrite the type discriminator, so `_to_json` raises `ValueError`
  (naming the type) for it instead of serialising it.
- **Conditional — #1836 landed first:** if `timeline.py` has #1836's PR row
  dataclass with a `kind` field (`opened` / `merged` / `closed`) when this step
  is implemented, rename that field to `action` in this step (row class,
  `load.py` mapping, `render.py` uses, their tests). If #1836 has not landed,
  #1836 must not name a row field `kind` (use e.g. `action`); the `ValueError`
  and its test enforce this.
- **Conditional — #1835 landed first:** if `timeline.py` has a comment row
  type and `render.py` has #1835's withholding helper (`[untrusted @login] body
  withheld`) when this step is implemented, `_to_json` applies that helper to
  a comment row's body, so `--json` never carries an untrusted body. If #1835
  has not landed, skip this; #1835 then applies it here.

## ALGORITHM

```
if is_dataclass(value) and not a class:
    if any(f.name == "kind" for f in fields(value)): raise ValueError(f"{type name}: field 'kind' is reserved for the type name")
    return {"kind": type(value).__name__, **{f.name: _to_json(getattr(value, f.name)) for f in fields(value)}}
if datetime: return value.astimezone(UTC).isoformat()
if timedelta: return value.total_seconds()
if tuple or list: return [_to_json(v) for v in value]
return value
```

## DATA

```json
{"kind": "IssueTimeline",
 "rows": [{"kind": "Period", "start": "2026-01-01T10:00:00+00:00", "duration": 300.0,
           "builds": [{"kind": "BuildEntry", "build": {"kind": "BuildInfo", ...}, "step": "implement"}],
           "bot_build": null, ...},
          {"kind": "StateChange", "at": "...", "event": "closed", "actor": "bob"}],
 "now": "...+00:00", "github_error": null, "jenkins_error": null,
 "jenkins_note": "searched the newest 100 builds of ...", "github_not_found": false}
```

## Tests (write first)

In `test_render.py` (reuse `_period`, `_entry`, `_timeline`; parse with `json.loads`):

- Top level has `kind == "IssueTimeline"` and the keys `rows`, `now`,
  `github_error`, `jenkins_error`, `jenkins_note`, `github_not_found`.
- Rows carry `kind` `Period`, `StateChange`, `BuildEntry`; a nested build has
  `kind == "BuildInfo"`.
- A period's child builds and `bot_build` are serialised nested.
- `duration` `timedelta(minutes=5)` → `300.0`; `None` duration → `null`.
- A datetime in a non-UTC zone comes out as the same instant ending in `+00:00`.
- Part errors and `jenkins_note` appear with their values.
- Output is a single line.
- A test-local frozen dataclass with a field named `kind`, passed to
  `_to_json` (directly or as a row of the timeline) → `ValueError`.
- Only if #1835 landed first (see HOW): a timeline with an untrusted
  author's comment → the comment's body text does not appear anywhere in the
  JSON output, and the withheld form does; a trusted author's body does appear.
