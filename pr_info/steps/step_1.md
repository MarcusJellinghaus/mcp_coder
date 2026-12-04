# Step 1 — Widen `strip_claude_footers`

See `pr_info/steps/summary.md` for context.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_1.md`).
> Implement step 1 only, test first. Write the parametrized tests in
> `tests/workflow_utils/test_commit_operations_parsing.py`, then rewrite
> `strip_claude_footers` in `src/mcp_coder/workflow_utils/commit_operations.py`
> as specified below. Don't change any caller. Run pylint, mypy and pytest and
> fix all issues. If an existing `TestStripClaudeFooters` test other than
> `test_strip_footers_case_sensitive` fails and the spec below doesn't explain
> it, write one line to `pr_info/.blocked.txt` naming the test, and stop.

## WHERE

- `src/mcp_coder/workflow_utils/commit_operations.py`
- `tests/workflow_utils/test_commit_operations_parsing.py`

## WHAT

```python
_CLAUDE_LINE = re.compile(
    r"^(?:🤖"
    r"|co-authored-by:\s*claude[^<]*<noreply@anthropic\.com>$"
    r"|claude-session:(?:\s|$)"
    r"|https://claude\.ai/code/session_\S*$)",
    re.IGNORECASE,
)
_TRAILER_LIKE = re.compile(r"^[^\s:]+:(?:\s|$)")

def strip_claude_footers(message: str) -> str: ...  # signature unchanged
```

## HOW

- Add `import re` and the two regexes at module level.
- The signature and the `workflow_utils/__init__.py` export stay as they are.
- Rewrite the docstring so it lists:
  - the Claude-line patterns;
  - the trailing-region rule;
  - that lines above the region and non-Claude lines inside it are kept as written.

## ALGORITHM

```
if not message: return ""
lines = message.replace("\r\n", "\n").split("\n")
start = len(lines); while start and lines[start-1].strip() is blank / _CLAUDE_LINE / _TRAILER_LIKE: start -= 1
out = lines[:start]
for line in lines[start:]: skip if _CLAUDE_LINE matches stripped line, or (line blank and out and not out[-1].strip()); else append (line if non-blank else "")
# `out` is empty when the region starts at index 0 (e.g. whitespace-only input, or a blank first line followed by trailers): never read out[-1] then
pop trailing blank lines from out; return "\n".join(out)
```

All matching uses `line.strip()`; kept lines are appended unchanged.

## DATA

Returns `str`:
- the cleaned message, without trailing blank lines;
- `""` if the message held only trailers and blank lines.

## Tests (write first)

Add one `@pytest.mark.parametrize` test to `TestStripClaudeFooters`, using
`pytest.param(..., id=...)` for each case. Each case is a message and the
expected result. Use these line constants:

- `CO = "Co-Authored-By: Claude <noreply@anthropic.com>"`
- `OPUS = "Co-Authored-By: Claude Opus 4.5 <noreply@anthropic.com>"`
- `SESS = "Claude-Session: https://claude.ai/code/session_abc"`
- `URL = "https://claude.ai/code/session_abc"`
- `BOT = "🤖 Generated with [Claude Code](https://claude.com/claude-code)"`
- `HUMAN = "Co-Authored-By: Jane <jane@x.org>"`

| id | message | expected |
|----|---------|----------|
| model-named co-author | `feat: x\n\n{OPUS}` | `feat: x` |
| claude-session | `feat: x\n\n{SESS}` | `feat: x` |
| co-author then session | `feat: x\n\n{OPUS}\n{SESS}` | `feat: x` |
| session then co-author | `feat: x\n\n{SESS}\n{OPUS}` | `feat: x` |
| claude then human | `feat: x\n\n{OPUS}\n{HUMAN}` | `feat: x\n\n{HUMAN}` |
| human then claude | `feat: x\n\n{HUMAN}\n{OPUS}` | `feat: x\n\n{HUMAN}` |
| lowercase | `feat: x\n\n{OPUS.lower()}` | `feat: x` |
| standard footer | `feat: x\n\nbody\n\n{BOT}\n\n{CO}` | `feat: x\n\nbody` |
| pr footer with bare url | `## Summary\n- a\n\n{BOT}\n\n{URL}` | `## Summary\n- a` |
| glued to prose | `feat: x\n\nbody\n{CO}` | `feat: x\n\nbody` |
| crlf | `feat: x\r\n\r\nbody\r\n\r\n{CO}\r\n` | `feat: x\n\nbody` |
| only trailers | `{CO}\n{SESS}` | `""` |
| empty session key | `Claude-Session:` | `""` |
| non-claude note kept | `feat: x\n\nNote: keep` | unchanged |
| closes-colon kept | `feat: x\n\nCloses: #1` | unchanged |
| one-line subject kept | `feat: x` | unchanged |
| trailer-like mid body kept | `feat: x\n\nKey: v\nprose line` | unchanged |
| markdown before footer | `## H\n\| a \| b \|\n- item\n\n{CO}` | `## H\n\| a \| b \|\n- item` |
| text after > kept | `feat: x\n\n{CO} extra` | unchanged |
| claude above closes-without-colon kept | `feat: x\n\n{CO}\nCloses #12` | unchanged |
| blank runs collapsed | `feat: x\n\nbody\n\n{CO}\n\n\nCloses: #1\n\n` | `feat: x\n\nbody\n\nCloses: #1` |
| blank runs collapsed around human | `feat: x\n\nbody\n\n{BOT}\n\n\n{HUMAN}` | `feat: x\n\nbody\n\n{HUMAN}` |

In the table:
- `\|` is an escaped pipe; the test strings contain a plain `|`.
- `\n` and `\r\n` are Python escapes.
- `{X}` is the constant `X` (use f-strings).

Rewrite `test_strip_footers_case_sensitive` as
`test_strip_footers_case_insensitive`. With the same input, the expected result
is `"feat: case test"`: the lowercase co-author line is now stripped.

All other existing tests in the file must pass unchanged.
