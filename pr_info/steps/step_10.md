# Step 10 — Split `check_provider` (extract function, behaviour unchanged)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_10.md` only.
> Extract the package, override and Ollama rows of `check_provider` into three private
> functions in the same module. Same rows, same order, same values. Remove its
> `noqa: C901`. One commit.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_provider_checks.py`

## WHAT

```python
def _package_rows(backend: str | None) -> dict[str, Any]:
    """``langchain_core`` and ``backend_package`` rows, with install hints."""

def _override_rows(
    config: Mapping[str, str | None],
    target: ResolvedTarget,
    key_source: str | None,
    key_overridden: bool,
) -> dict[str, Any]:
    """Advisory rows: ``base_url_shape``, ``base_url_redirect``, ``api_key_override``."""

def _ollama_rows(
    model: str | None, api_key: str | None, base_url: str | None
) -> dict[str, Any]:
    """``ollama_daemon`` and, with a model, ``ollama_tools_capability``."""
```

## HOW

- Each helper builds its rows into a new dict in today's order; `check_provider` calls
  `result.update(...)` at the place where the block stands today. `dict.update` appends
  new keys at the end, so the order of rows stays the same.
- `_package_rows` also computes `extra = BACKEND_EXTRAS.get(backend or "", BASE_EXTRA)`.
- `_ollama_rows` is called only when `backend == "ollama"` and keeps the lazy
  `from . import _models`.
- All comments move with their code. No new imports: the module stays in the
  `langchain_model_layer` contract.

## ALGORITHM

```
result = contract rows (unchanged)
result["effective_config"] = ...            (unchanged)
result.update(_package_rows(backend))
result.update(_override_rows(config, target, key_source, key_overridden))
if backend == "ollama": result.update(_ollama_rows(model, api_key, config.get("base_url")))
models rows, overall_ok                     (unchanged)
```

## DATA

The same `dict[str, Any]` as today, with the same key order.

## TESTS

- `tests/llm/providers/langchain/test_langchain_provider_checks.py`: stays unchanged
  and must pass. Add one test that fixes the key order of `check_provider`'s result for
  an `openai` and an `ollama` config (with `_check_package_installed` and the `_models`
  probes patched), run it against the unchanged code first. If it fails there, write one
  line to `pr_info/.blocked.txt` and stop.
  - The `openai` case uses a config and a monkeypatched environment that produce all
    three advisory rows: no `base_url` in the config (under `openai` an explicit
    `base_url` suppresses the redirect row), a redirect variable such as
    `OPENAI_BASE_URL` set to a URL whose shape triggers `base_url_shape` (the shape is
    checked on the resolved target) and that produces `base_url_redirect`, and an
    API-key variable that overrides the config `api_key` (`api_key_override`). The test
    asserts that the three rows are present and in this order.
  - Both cases `monkeypatch.delenv(..., raising=False)` every redirect and API-key
    variable they do not set (e.g. `OLLAMA_HOST`, `OPENAI_BASE_URL` and the provider
    API-key variables), so the result does not depend on the CI environment.
- Slow or integration tests: none.

## Done when

`check_provider` has no `noqa: C901`, and its rows and their order are unchanged.
