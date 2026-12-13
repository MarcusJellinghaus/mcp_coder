# Step 1 — JSON conversion, redaction and `row_details_text`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_1.md` only.
> Write the tests first (`tests/hub/core/test_diagnostics.py`), then create
> `src/mcp_coder/hub/core/diagnostics.py` with `to_jsonable`, `scrub_text`, `clean` and
> `row_details_text`. Do not add `build_diagnostics` yet and do not touch the UI.
> Run the project's checks for the changed modules and make them pass; one commit.

## WHERE

- New: `src/mcp_coder/hub/core/diagnostics.py`
- New: `tests/hub/core/test_diagnostics.py`

## WHAT

```python
MAX_TEXT = 2000          # chars per string after clean()
MAX_ITEMS = 1000         # items per list after clean()

def key_text(key: IssueKey) -> str: ...            # "owner/repo#N"
def to_jsonable(obj: object) -> Any: ...
def scrub_text(text: str) -> str: ...
def clean(obj: Any) -> Any: ...                     # input: output of to_jsonable
def row_details_text(row: RowView) -> str: ...
```

Module docstring: Qt-free; imported only from `hub/ui` — nothing in `hub/core` may import
it (import cycle through `publish`).

## HOW

- Imports: `REDACTED_VALUE`, `SENSITIVE_KEY_PATTERNS` from `mcp_coder.utils.log_utils`
  (the shim; never `mcp_coder_utils`). `Attention`, `IssueKey`, `PartKey`, `RowView` from
  `.model`; `PR_CELL` from `.assess.pr_cell`.
- No other module changes.

## ALGORITHM

`to_jsonable(obj)` — check order matters (`IntEnum` before `int`, NamedTuple before tuple):
```
None/bool/str → as is; Enum → obj.name; int/float → as is; datetime/date → isoformat()
RowView → key_text(obj.key)
tuple with _asdict → to_jsonable(obj._asdict())
dataclass instance → {f.name: to_jsonable(getattr(obj, f.name)) for f in fields(obj)}
Mapping → {_key(k): to_jsonable(v)}   # IssueKey-shaped (str, int) tuple → key_text, PartKey → .name, else str(k)
set/frozenset → [to_jsonable(v) for v in sorted(obj, key=str)]; list/tuple → [to_jsonable(v) ...]; else str(obj)
```

`scrub_text(text)`:
```
_KEYS = "|".join(re.escape(p) for p in sorted(SENSITIVE_KEY_PATTERNS))
_TOKEN_RE = r"\b(?:gh[opsu]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,})|\bBearer\s+[A-Za-z0-9._~+/=-]+"   # (?i) for Bearer
_PAIR_RE  = (?i)\b([\w.-]*(?:_KEYS)[\w.-]*)(["']?\s*[=:]\s*)("[^"]*"|'[^']*'|[^\s,;&"']+)
text = _TOKEN_RE.sub(REDACTED_VALUE, text)        # first: a pair value stops at whitespace,
return _PAIR_RE.sub(lambda m: m[1] + m[2] + REDACTED_VALUE, text)   # so "token=Bearer x" needs the token rule
# no bare-hex rule: 40-hex SHAs survive
```

`clean(obj)`:
```
dict → {k: REDACTED_VALUE if any(p in k.lower() for p in SENSITIVE_KEY_PATTERNS) else clean(v)}
list → items = [clean(v) for v in obj[:MAX_ITEMS]]; append f"…and {n - MAX_ITEMS} more" when longer
str  → s = scrub_text(obj); cap at MAX_TEXT: s[:MAX_TEXT] + f"…(+{len(s) - MAX_TEXT} chars)"
else → obj
```

`row_details_text(row)` — lines, joined with `\n`:
```
f"Attention: {row.attention.name}" + one "  <reason>" line per attention reason
"Why:" + "  <line>" per row.why                          (only when any)
f"Listed because: {', '.join(row.selected_by)}"
"PR flags:" + "  <flag.text>: <flag.source>" per PR_CELL flag   (only when any)
"Held:" + "  <reason.text>" per row.hold_reasons          (only when any)
```

## DATA

- `to_jsonable` returns only `dict[str, …]`, `list`, `str`, `int`, `float`, `bool`, `None`
  → `json.dumps` always succeeds.
- `clean` returns the same shape, redacted and capped.

## Tests (`tests/hub/core/test_diagnostics.py`, written first)

Use `make_row` from `tests/hub/builders.py`.
- `to_jsonable`: `Attention.RED` → `"RED"` (also as a dict value inside a dataclass);
  a NamedTuple → dict; `{("o/r", 5): 1}` → `{"o/r#5": 1}`; `{PartKey("cpu"): 1}` →
  `{"cpu": 1}`; `frozenset({1, "a", ("x", 2)})` sorts without error; datetime → ISO;
  a nested `RowView` → `"o/r#N"`; an arbitrary object → `str`; `json.dumps` of every
  result succeeds. Do not assert the exact field set of `PrCell` / `GroupNode`.
- `scrub_text`: `ghp_` + 36 alnum, `github_pat_…`, `Authorization: Bearer abc.def`,
  `api_token=abc123`, `"password": "hunter2"` → secret gone, `***` present, key kept for
  pairs; `token: Bearer abc.def` and `auth_token=Bearer abc.def` → neither `abc.def` nor any
  part of it remains; a 40-hex SHA alone and as `head_sha=<sha>` is unchanged.
- `clean`: `{"api_token": "x"}` and `{"Password": {"a": 1}}` → `"***"`; nested in a list;
  a string over `MAX_TEXT` is cut with the `…(+N chars)` suffix; a list over `MAX_ITEMS`
  ends with `"…and K more"`.
- `row_details_text`: a red row with reasons, why-lines, `selected_by`, a `PR_CELL` with
  flags and a `HoldReason` → lines in the order above; a plain row has no `Why:`,
  `PR flags:` or `Held:` line.
