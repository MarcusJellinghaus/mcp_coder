# Optional Dependencies

mcp-coder uses PyPI [extras](https://peps.python.org/pep-0508/) to gate
optional features behind opt-in installs. This page lists every extra the
project publishes.

> Note: The `[mcp]` section in `config.toml` (runtime `default_config_path`)
> is unrelated to pip extras and is not covered here — see
> `docs/configuration/config.md`.

## Extras overview

| Extra | What it enables | When to install |
|---|---|---|
| `python` | `mcp-tools-py` — the Python toolkit, its MCP server and checkers (black, isort, ruff, pylint, mypy, pytest, …) | Python repos: needed for `toolkit = "mcp-tools-py"`; included in `dev` |
| `types` | mypy type-stub packages | Local dev (PROJECT venv), for mypy type resolution |
| `typecheck` | mypy + `[types]` stubs | The CI mypy job installs it; `dev` does not include it |
| `test`  | pytest plugins (`pytest-asyncio`, `pytest-xdist`, textual-snapshot) | Local test runs |
| `mlflow` | MLflow conversation logging + analytics | Enabling MLflow integration |
| `tui`    | `textual-dev` dev tooling | Hacking on the iCoder TUI |
| `langchain-base` | langchain-core + MCP adapters + langgraph + httpx — **shared runtime** | Rarely installed directly; a building block for the per-provider extras |
| `langchain-openai` | `[langchain-base]` + OpenAI wrapper (`tiktoken` transitive) | Using OpenAI via LangChain |
| `langchain-gemini` | `[langchain-base]` + Google GenAI wrapper (`grpcio`, `protobuf` transitive — heavy native wheels) | Using Gemini via LangChain |
| `langchain-anthropic` | `[langchain-base]` + Anthropic wrapper (pure Python, small) | Using Anthropic via LangChain without OpenAI/Google dependencies |
| `langchain-ollama` | `[langchain-base]` + Ollama wrapper | Using Ollama via LangChain |
| `langchain` | Meta: all four `[langchain-*]` providers | Full LangChain install (identical to historical `[langchain]`) |
| `hub` | `PySide6` — the hub's desktop window (`hub.ui`) | Using the hub |
| `hub-test` | `PySide6-Essentials` + `pytest-qt` for the `hub_ui_integration` tests | CI integration-tests job; not part of `dev` / `test` |
| `hub-test-win` | `[hub-test]` on Windows only, nothing elsewhere | Named in `[tool.mcp-coder.install] extras`, so Windows setups get Qt and Linux setups stay Qt-free |
| `dev` | `[types,test,langchain,mlflow,tui,python]` (`langchain` = all four providers) + lint/architecture tooling | Full local development setup |

## Import patterns

A missing extra must never break import or the default path. Code that touches
an optional library uses one of these patterns:

1. **Shared modules** (imported on every run): import the optional library
   lazily inside the function, or go through an availability helper
   (`is_mlflow_available`, `_check_agent_dependencies`).
2. **Provider backend modules**, imported only on the optional path: a
   module-level `try`/`except ImportError` that re-raises `ImportError` with
   the install hint, e.g.
   `Install with: pip install "mcp-coder[langchain-<backend>]"`.
3. **Type hints only:** import under `if TYPE_CHECKING:`.
4. **Quiet fallback** (`try`/`except ImportError` without re-raise): only
   where degraded behaviour is intended. Probes of vendor SDKs belong at the
   point of use, resolved lazily — not as module-level imports, which slow
   down startup.

Install hints name the most specific extra, never a raw PyPI package or the
generic `[langchain]` meta extra. The LangChain specs live in
`llm/providers/langchain/_product.py` (`BACKEND_EXTRAS`, `BASE_EXTRA`); the
mlflow and python hints use literals in `llm/mlflow_verify.py` and
`cli/commands/verify/environment.py`. `tests/test_pyproject_config.py` checks
every spec against `pyproject.toml`.

import-linter keeps the langchain-family libraries (`langchain*`,
`langgraph`, `openai`, `anthropic`, `google`, `ollama`, …) inside
`mcp_coder.llm.providers.langchain`; no other package may import them.

## Naming note — `[langchain-gemini]` wraps `langchain-google-genai`

Extra names follow **user-facing terminology** (provider keys in user config,
env vars, internal module names: `gemini_backend.py`), not PyPI package
names. So:

- `[langchain-gemini]` → installs PyPI `langchain-google-genai`
- `[langchain-anthropic]` → installs PyPI `langchain-anthropic` (same name)
- `[langchain-openai]` → installs PyPI `langchain-openai` (same name)
- `[langchain-ollama]` → installs PyPI `langchain-ollama` (same name)

## Why split by provider?

- `langchain-google-genai` pulls `grpcio` + `protobuf` — heavy native wheels,
  sometimes blocked in corporate Python environments.
- `langchain-openai` pulls `tiktoken` (C extension).
- `langchain-anthropic` and `langchain-ollama` are small, pure-Python.

Splitting lets Anthropic-only or Ollama-only users avoid the native-wheel
cost. Users who want everything still `pip install mcp-coder[langchain]` and
get the identical package set as before.
