# Step 1 — Lazy vendor-SDK probes in `_exceptions.py`

## LLM prompt

> Read `pr_info/steps/summary.md` (section "2. Lazy vendor-SDK probes") and this file.
> Implement step 1 only, test first: update the tests listed below, then change
> `_exceptions.py`, `_models.py` and `_setup.py`, until the changed modules' tests pass.
> `_exceptions.py` must not import httpx, openai, anthropic or google.genai, and must
> not cache anything. Make one commit for this step.

## WHERE

- `src/mcp_coder/llm/providers/langchain/_exceptions.py`
- `src/mcp_coder/llm/providers/langchain/_models.py`
- `src/mcp_coder/llm/providers/langchain/_setup.py`
- `tests/llm/providers/langchain/test_langchain_exceptions.py`
- `tests/llm/providers/langchain/test_langchain_models.py`
- `tests/llm/providers/langchain/test_langchain_provider.py`
- `tests/llm/providers/langchain/test_langchain_dialed_host.py`
- `.importlinter` (comment only)

## Tests first

1. `test_langchain_exceptions.py`
   - Import `connection_errors`, `openai_auth_errors`, `anthropic_auth_errors`,
     `google_client_errors` instead of the four tuples.
   - `TestErrorTuples` calls the functions: `OSError not in connection_errors()`,
     `ConnectionError in connection_errors()`, the httpx test asserts
     `httpx.ConnectError in connection_errors()` (it imports httpx first), the
     three `isinstance(..., tuple)` checks call the functions, and
     `LLMMCPLaunchError not in connection_errors()`.
   - `TestIsGoogleAuthError`: patch
     `mcp_coder.llm.providers.langchain._exceptions.google_client_errors` with
     `return_value=(type(exc),)` (or `return_value=()` for the "not installed" case).
   - New class `TestSdkProbe`, parametrized over all four probe functions and the
     `sys.modules` key each one reads:

     | Function | Key | Loaded stub | Expected when loaded |
     |---|---|---|---|
     | `connection_errors` | `httpx` | `SimpleNamespace(ConnectError=_FakeErrA, ConnectTimeout=_FakeErrB)` | `(_FakeErrA, _FakeErrB, ConnectionError)` |
     | `openai_auth_errors` | `openai` | `SimpleNamespace(AuthenticationError=_FakeErrA)` | `(_FakeErrA,)` |
     | `anthropic_auth_errors` | `anthropic` | `SimpleNamespace(AuthenticationError=_FakeErrA)` | `(_FakeErrA,)` |
     | `google_client_errors` | `google.genai.errors` | `SimpleNamespace(ClientError=_FakeErrA)` | `(_FakeErrA,)` |

     `_FakeErrA` / `_FakeErrB` are local `Exception` subclasses.
     - `test_reads_loaded_module`: `patch.dict(sys.modules, {key: stub})` → the
       "Expected when loaded" tuple. This pins each function to its exact key, so a
       typo such as a wrong `google.genai.errors` key fails here.
     - `test_returns_fallback_when_not_loaded`: for each of `None`, `MagicMock()` and
       absent (`patch.dict(sys.modules)`, then `sys.modules.pop(key, None)`), the
       three auth functions return `()`.
     - `test_connection_errors_fallback`: with `sys.modules["httpx"]` set to `None`,
       to `MagicMock()`, or absent, `connection_errors()` returns exactly
       `(ConnectionError,)`.
2. `test_langchain_models.py`: replace each `patch(f"{_MODELS}.OPENAI_AUTH_ERRORS", (_FakeAuthError,))`
   with `patch(f"{_MODELS}.openai_auth_errors", return_value=(_FakeAuthError,))`. Do the
   same for `GOOGLE_CLIENT_ERRORS` → `google_client_errors` and `ANTHROPIC_AUTH_ERRORS` →
   `anthropic_auth_errors` (6 patches).
3. `test_langchain_provider.py` (3 patches) and `test_langchain_dialed_host.py`
   (2 patches): the same rewrite, with `_SETUP` as the target module.

## WHAT

`_exceptions.py` — remove the four `try: import …` blocks and the four tuples. Add:

```python
import sys

def _sdk_classes(module: str, *names: str) -> tuple[type[Exception], ...]: ...
def connection_errors() -> tuple[type[Exception], ...]: ...
def openai_auth_errors() -> tuple[type[Exception], ...]: ...
def anthropic_auth_errors() -> tuple[type[Exception], ...]: ...
def google_client_errors() -> tuple[type[Exception], ...]: ...
```

`is_google_auth_error(exc)` keeps its signature and calls `google_client_errors()` once
into a local variable.

## ALGORITHM

```
_sdk_classes(module, *names):
    mod = sys.modules.get(module)            # never imports
    if mod is None: return ()
    found = [getattr(mod, n, None) for n in names]
    return tuple(c for c in found if isinstance(c, type) and issubclass(c, Exception))

connection_errors()     -> (*_sdk_classes("httpx", "ConnectError", "ConnectTimeout"), ConnectionError)
openai_auth_errors()    -> _sdk_classes("openai", "AuthenticationError")
anthropic_auth_errors() -> _sdk_classes("anthropic", "AuthenticationError")
google_client_errors()  -> _sdk_classes("google.genai.errors", "ClientError")
```

## HOW

- Keep the existing comment on why `OSError` is excluded from connection errors;
  move it onto `connection_errors()`.
- Update the section comment "Try-import fallback tuples" to say that the SDKs
  are looked up in `sys.modules` when an error is classified, and why: an
  instance of a vendor error implies its SDK is loaded, and importing the SDKs
  here would cost seconds at startup. Put the "no cache" reason in a comment too:
  tests swap SDK modules in `sys.modules`.
- `_models.py`: import the four functions instead of the tuples. Each
  `except X_ERRORS as exc:` becomes `except x_errors() as exc:`.
- `_setup.py`: import the functions. `_auth_errors_for_backend` returns
  `openai_auth_errors()` / `anthropic_auth_errors()` / `google_client_errors()`.
  `_handle_provider_error` uses `isinstance(exc, connection_errors())`.
- Tests patch the functions where they are called (`_models.<fn>`, `_setup.<fn>`,
  `_exceptions.google_client_errors` for `is_google_auth_error`).
- `.importlinter`: update the comment on the `langchain_vendor_sdk_isolation`
  contract (lines 347-348) so it no longer names "the vendor error probes in
  _exceptions.py" as an allowed vendor-SDK import. Leave its `ignore_imports`
  entries unchanged.

## DATA

Each function returns a `tuple[type[Exception], ...]`: empty when the SDK isn't
loaded, and `connection_errors()` always ends with `ConnectionError`.

## Done when

- No module-level `import httpx` / `openai` / `anthropic` / `google.genai` in `_exceptions.py`.
- No remaining reference to the four old tuple names in `src/` or `tests/`.
- The changed modules' tests and the project's checks pass.
