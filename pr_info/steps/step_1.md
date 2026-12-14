# Step 1 — Failure-comment parser next to `build_failure_comment`

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement step 1 only, test first: write the tests below, then the code, then make
> all checks pass. One commit.

## WHERE

- `src/mcp_coder/workflow_utils/failure_handling.py`
- `tests/workflow_utils/test_failure_comment.py`

## WHAT

```python
FAILURE_KINDS: tuple[str, ...] = ("Failed", "Handed Off", "Crashed")
_HEADING_PREFIX = "## ❌ "
_BUILD_PREFIX = "**Build:** "


@dataclass(frozen=True)
class FailureComment:
    """Parsed workflow failure / hand-off / crash comment (inverse of build_failure_comment)."""

    title: str
    kind: str              # one of FAILURE_KINDS
    error: str | None      # first line of the Error value
    reason: str | None     # first line of the Reason value
    build_url: str | None  # value of the first "**Build:** " line in the body


def parse_failure_comment(body: str) -> FailureComment | None: ...
```

## HOW

- `build_failure_comment` builds its heading with `_HEADING_PREFIX`
  (`f"{_HEADING_PREFIX}{title} {kind}"`) and its docstring names `FAILURE_KINDS` for
  `kind`. No behaviour change of the builder.
- No caller yet; step 2 uses the parser.

## ALGORITHM

```
lines = body.splitlines()                       # handles \r\n
if no lines or not lines[0].startswith(_HEADING_PREFIX): return None
heading = lines[0][len(prefix):].strip(); kind = first k in FAILURE_KINDS with heading.endswith(" " + k)
title = heading[:-len(kind)].strip(); if no kind or no title: return None
fields = {}: for line in lines[1:] until first blank line: if line starts "**" and has ":** ": label, value = split once; keep first occurrence, value stripped
build = first line in ALL lines starting with _BUILD_PREFIX, rest stripped
return FailureComment(title, kind, fields.get("Error") or None, fields.get("Reason") or None, build or None)
```

Only the first line of a field value is used: continuation lines of a multi-line
`Error` don't start a field and are ignored. `Build` is searched in the whole body,
because blank lines inside an `Error` value end the field block early.

## DATA

`FailureComment | None` — `None` for any comment that isn't a workflow heading with
one of the three kinds and a non-empty title.

## Tests (`tests/workflow_utils/test_failure_comment.py`, new class `TestParseFailureComment`)

Build inputs with the file's `_build(...)` helper (`build_failure_comment` with
`_branch_head` patched) and `patch.dict(os.environ, {"BUILD_URL": ...})`:

- each of `FAILURE_KINDS` round-trips: title (with spaces, e.g. `"Fix Conflict"`) and kind.
- `Error` present → `error`, `reason` `None`; only `Reason` → `reason`; neither → both `None`.
- `BUILD_URL` set → `build_url`; unset → `None`.
- `Error` value with blank lines (e.g. `"stderr:\n\nline"`) → `error == "stderr:"`
  and `build_url` still found.
- `extra_section` with a `**Error:** other` line after the blank line is not read as a field.
- the body with `\n` replaced by `\r\n` parses the same.
- foreign comments → `None`: plain text, empty string, `## ❌ Something else`,
  `## ❌ Failed` (no title), heading not on the first line.
