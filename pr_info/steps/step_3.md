# Step 3 — `text_parts` helper; langchain text mode returns plain text (fixes bug 2)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` only.
> Bug fix: langchain text mode calls `str(content)` and shows the Python repr of block
> content. Add `text_parts` to `_messages.py` with its unit tests, write the failing
> tests for `_ask_text` and `_ask_text_stream`, then use the helper in both. One commit.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_messages.py` — new `text_parts`
- `src/mcp_coder/llm/providers/langchain/_text.py` — `_ask_text`, `_ask_text_stream`
- `tests/llm/providers/langchain/test_text_parts.py` (new)
- `tests/llm/providers/langchain/test_langchain_streaming.py` — new tests for the
  streaming path; put the `_ask_text` tests next to the existing `_ask_text` tests (find
  them with a search for `_ask_text(`)

## WHAT

```python
def text_parts(content: object) -> list[str]:
    """Return the text of a message content, one entry per text part.

    A string is returned whole, even when empty. A list gives its non-empty text
    blocks and bare strings in order, as langchain's own ``.text`` does; other
    block types (thinking, tool_use, ...) are left out.
    """
```

`_messages.py` keeps importing nothing from its own package. `text_parts` imports
nothing at all.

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
if isinstance(content, str): return [content]
parts = []
for item in content (if list, else return []):
    text = item if str else item["text"] if dict with type == "text" else ""
    if text: parts.append(str(text))
return parts
```

## DATA

`list[str]`. Examples:
- `"Hi"` → `["Hi"]`, `""` → `[""]`
- `[{"type": "text", "text": "Hi"}]` → `["Hi"]`
- `["Hello ", {"type": "text", "text": "world"}]` → `["Hello ", "world"]`
- `[{"type": "thinking", "thinking": "..."}]` → `[]`
- `[]` → `[]`

## TESTS

- `tests/llm/providers/langchain/test_text_parts.py` (new): the examples above, plus a
  text block with empty `text` being skipped.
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
