# Step 3 — `text_parts` helper; langchain text mode returns plain text (fixes bug 2)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only.
> Bug fix: langchain text mode calls `str(content)` and shows the Python repr of block
> content. Add `text_parts` to `_messages.py` with its unit tests, write the failing
> tests for `_ask_text` and `_ask_text_stream`, then use the helper in both. One commit.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_messages.py` — new `text_parts`
- `src/mcp_coder/llm/providers/langchain/_text.py` — `_ask_text`, `_ask_text_stream`
- `tests/llm/providers/langchain/test_langchain_messages.py` — `text_parts` unit tests
- `tests/llm/providers/langchain/test_langchain_streaming.py` — new tests for the
  streaming path; put the `_ask_text` tests next to the existing `_ask_text` tests (find
  them with a search for `_ask_text(`)

## WHAT

```python
def text_parts(content: object) -> Iterator[str]:
    """Yield the text of a message content, one entry per text part.

    A string is yielded whole, even when empty. A list yields its non-empty text
    blocks and bare strings in order, as langchain's own ``.text`` does; other
    block types (thinking, tool_use, ...) are left out. A generator, so a caller
    that streams the parts has sent the earlier ones before a later block fails.
    """
```

`_messages.py` keeps importing nothing from its own package; the only new import is
`Iterator` from `collections.abc`. Callers that need the whole text use
`"".join(text_parts(...))`.

## HOW

- `_ask_text`: `text = "".join(text_parts(ai_msg.content))`. `text` and
  `raw["response_content"]` use it. The history still stores the native `ai_msg`
  (`serialize_messages(lc_messages + [ai_msg])`), which keeps thought signatures.
- `_ask_text_stream`: for each chunk, after `raw_line`:
  `for part in text_parts(chunk.content): yield text_delta(part); all_text_parts.append(part)`.
  A string chunk gives `[content]`, so string chunks are emitted as today, empty ones
  included. A list emits one `text_delta` per non-empty part and nothing when it has no
  text. The stored `AIMessage(content=full_text)` therefore holds plain text.

## ALGORITHM (text_parts)

```
if isinstance(content, str): yield content; return
if not isinstance(content, list): return
for item in content:
    text = item if str else item.get("text", "") if dict with type == "text" else ""
    if text: yield str(text)
```

A text block with no `text` key is skipped, as today, and never raises `KeyError`.

## DATA

`Iterator[str]`. Examples (shown as `list(text_parts(...))`):
- `"Hi"` → `["Hi"]`, `""` → `[""]`
- `[{"type": "text", "text": "Hi"}]` → `["Hi"]`
- `["Hello ", {"type": "text", "text": "world"}]` → `["Hello ", "world"]`
- `[{"type": "thinking", "thinking": "..."}]` → `[]`
- `[]` → `[]`

## TESTS

- `tests/llm/providers/langchain/test_langchain_messages.py` (existing test file of
  `_messages.py`), new tests: the examples above (compared as `list(text_parts(...))`),
  plus a text block with empty `text` and a text block with no `text` key, both
  skipped.
- **Failing first** (run before the fix: they must fail; if any passes before the fix,
  write one line to `pr_info/.blocked.txt` and stop):
  - `_ask_text` with `ai_msg.content = [{"type": "text", "text": "Hi"}]` → `text == "Hi"`
    and `raw_response["response_content"] == "Hi"`; the stored history still holds the
    block list.
  - `_ask_text_stream` with chunks `[{"type": "text", "text": "Hi"}]`, `[]` and
    `" there"` → text deltas are exactly `["Hi", " there"]`, and the stored AI message
    content is `"Hi there"`.
- The existing streaming tests (string chunks) stay unchanged and must pass.
- Slow or integration tests: none (`langchain_integration` calls external providers and
  is not run here).

## Done when

langchain text mode returns and prints plain text for block content, blocking and
streaming, and the streaming history stores plain text.
