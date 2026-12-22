# review-plan review log 1

## Round 1 — 2026-12-22

**Findings**:

pr_info/steps/step_6.md:108 — high — The TESTS item "`translate` is lazy: the first delta is produced before a failing later block raises" cannot pass with the planned helper. `text_parts` (step_3.md:22, summary.md:53) returns a finished `list[str]`, so a block that fails raises before any delta from that chunk is yielded. This also breaks the issue constraint "translate lazily, if a later block fails the earlier text has already been sent". Fix: make `text_parts` a generator (`Iterator[str]`), have callers that need the whole text use `"".join(...)`, and name the failure the test injects (for example a content iterable that raises after its first item).
pr_info/steps/step_3.md:51 — medium — The ALGORITHM reads `item["text"]` for a text block. Today's agent stream and `_summarize_messages` read `block.get("text", "")`, so once step 4 switches them to the helper, a text block without a `text` key raises `KeyError` where today it is skipped. That is a behaviour change outside the allowed visible changes (issue Decision 2). Use `.get("text", "")`.
pr_info/steps/step_3.md:67 — medium — The `text_parts` unit tests go into a new `test_text_parts.py`, but `tests/llm/providers/langchain/test_langchain_messages.py` already exists as the test file for `_messages.py`. Put them there to keep one test file per module (planning_principles "Test structure mirrors source structure"); update summary.md:130 to match.
pr_info/steps/step_10.md:63 — medium — The key-order test does not say which config triggers the advisory rows (`base_url_shape`, `base_url_redirect`, `api_key_override`). Without them the test would still pass if `_override_rows` reordered them. It also does not isolate the environment variables that drive `redirect_env_in_effect` and `_resolve_api_key` (e.g. OLLAMA_HOST, OPENAI_BASE_URL, the API-key variables), so it depends on the CI environment. Require a config plus monkeypatched environment that produces all three advisory rows, and clear the redirect and key variables otherwise.

**Decisions**:

tasks

- In pr_info/steps/step_3.md and pr_info/steps/summary.md:53, change `text_parts` to a generator returning `Iterator[str]`. Callers that need the whole text use `"".join(text_parts(...))`. In pr_info/steps/step_6.md:108, say how the laziness test makes a later block fail: a content iterable that raises after yielding its first item. The test asserts that the first delta was produced before the error.
- In the ALGORITHM at pr_info/steps/step_3.md:51, read a text block with `item.get("text", "")`, not `item["text"]`. A text block with no `text` key must still be skipped, as today, not raise `KeyError`.
- In pr_info/steps/step_3.md:67, move the `text_parts` unit tests into the existing `tests/llm/providers/langchain/test_langchain_messages.py` instead of a new `test_text_parts.py`. Update pr_info/steps/summary.md:130 to match.
- In pr_info/steps/step_10.md:63, have the key-order test use a config and monkeypatched environment that produce all three advisory rows (`base_url_shape`, `base_url_redirect`, `api_key_override`). The test asserts their order and clears (monkeypatch.delenv) the redirect and API-key variables it does not set, e.g. OLLAMA_HOST, OPENAI_BASE_URL and the provider API-key variables, so the result does not depend on the CI environment.

**Changes**:

applied
applied
applied
applied
applied
