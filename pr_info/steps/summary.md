# Summary — #1545: lazy package `__init__` and lazy vendor-SDK probes

## Goal

`mcp-coder --version` and other light commands spend ~6.5 s importing before they do anything.
Two module-level import chains cause almost all of it:

1. `mcp_coder/__init__.py` eagerly imports its whole public API. That pulls in the
   LangChain provider stack (via `verify_langchain`) and `mcp_workspace.checks.branch_status`
   (via `collect_branch_status`).
2. `llm/providers/langchain/_exceptions.py` imports httpx, openai, anthropic and
   google-genai at module level, only to build exception tuples.

After this change, importing `mcp_coder` loads only `_depcheck` and the version
metadata. `_exceptions.py` imports none of the vendor SDKs.

## Architectural / design changes

### 1. Lazy root package (`src/mcp_coder/__init__.py`)

- PEP 562 module-level `__getattr__`. A `_LAZY_IMPORTS: dict[str, str]` maps each
  public name to its relative module (e.g. `"prompt_llm": ".llm.interface"`).
  On first access the name is resolved with `importlib.import_module(module, __name__)`
  and cached in `globals()`, so `__getattr__` runs only once per name.
- Stay eager: the `_depcheck` guard (still the first statement after the docstring),
  `__version__`, and the literal `__all__` (mypy needs a literal list for the
  re-exports).
- The current imports move under `if TYPE_CHECKING:`, so mypy keeps the real
  types. This is the same pattern `workflow_utils/__init__.py` already uses.
- `# isort: skip_file` and its comment are removed. They only protected the
  guard-before-heavy-imports order, and there are no heavy runtime imports left.
- Trade-off (accepted in the issue): a misspelled `mcp_coder.<name>` is `Any` to mypy.

### 2. Lazy vendor-SDK probes (`llm/providers/langchain/_exceptions.py`)

- The four module-level tuples (`CONNECTION_ERRORS`, `OPENAI_AUTH_ERRORS`,
  `ANTHROPIC_AUTH_ERRORS`, `GOOGLE_CLIENT_ERRORS`) are replaced by four functions:
  `connection_errors()`, `openai_auth_errors()`, `anthropic_auth_errors()` and
  `google_client_errors()`. They share one helper, `_sdk_classes()`.
- `_sdk_classes()` reads `sys.modules.get(...)`. It never imports anything, and it
  keeps only real exception classes, so `MagicMock` / `None` entries that tests put
  in `sys.modules` are skipped.
- No cache. With a cache, the first test in an xdist worker would decide the result
  for all later tests.
- Behaviour is unchanged. A vendor exception instance can only exist once its SDK
  is loaded, so reading `sys.modules` at classification time finds the same classes
  the old imports did.
- Callers (`_models.py`, `_setup.py`) call the functions at the point of use.
  There is no module `__getattr__` on `_exceptions`, because that would undo the laziness.
- The annotations stay `tuple[type[Exception], ...]`, and the filter is
  `issubclass(cls, Exception)`: every vendor error is an `Exception`, and the
  callers' types don't change.
- The `langchain_model_layer` import-linter contract is unaffected: `sys` is stdlib.

### 3. Startup guard (`tests/cli/test_startup_imports.py`)

- The fresh-interpreter probe now prints every loaded module, not only `mcp_coder.*`.
- New third-party block list for each invocation:
  - `--version`: `langchain_core`, `google.genai`, `openai`, `anthropic`, `httpx`,
    `mcp_workspace.checks.branch_status`.
  - `check file-size --help`: `langchain_core`, `google.genai`, `openai`, `anthropic`, `httpx`.
    This command needs `mcp_workspace.checks.file_sizes` itself, so the whole
    `mcp_workspace.checks` package can't be blocked.
- No timing assertions. Timings and the `mcp_coder` module count go in the PR
  description only.

## Files created / modified

| File | Change |
|---|---|
| `src/mcp_coder/__init__.py` | modify — lazy `__getattr__`, `_LAZY_IMPORTS`, `TYPE_CHECKING` imports |
| `src/mcp_coder/llm/providers/langchain/_exceptions.py` | modify — tuples → functions reading `sys.modules` |
| `src/mcp_coder/llm/providers/langchain/_models.py` | modify — call the functions |
| `src/mcp_coder/llm/providers/langchain/_setup.py` | modify — call the functions |
| `tests/llm/providers/langchain/test_langchain_exceptions.py` | modify — functions instead of tuples, new probe test |
| `tests/llm/providers/langchain/test_langchain_models.py` | modify — patch targets |
| `tests/llm/providers/langchain/test_langchain_provider.py` | modify — patch targets |
| `tests/llm/providers/langchain/test_langchain_dialed_host.py` | modify — patch targets |
| `.importlinter` | modify — `langchain_vendor_sdk_isolation` comment no longer names `_exceptions.py` |
| `tests/test_depcheck.py` | modify — rewrite `test_guard_precedes_heavy_imports` |
| `tests/test_module_exports.py` | modify — lazy map == `__all__`, every name importable |
| `tests/cli/test_startup_imports.py` | modify — third-party block list |
| `tests/test_package_structure.py` | modify — allow `def __getattr__` in the root `__init__` |
| `docs/architecture/architecture.md` | modify — "Guard" bullet (CLI commands section) |

No new files and no new folders.

## Steps

1. [step_1.md](step_1.md) — lazy vendor-SDK probes in `_exceptions.py` and their callers.
2. [step_2.md](step_2.md) — lazy root `__init__` and the extended startup guard.

The two steps are independent. The guard in step 2 depends only on the lazy root,
because `--version` and `check file-size --help` never reach `_exceptions.py` once
the root is lazy.

## Out of scope

- Thinning `utils/__init__` / `checks/__init__` (#407; it extends the guard later).
- `gh-tool get-base-branch --help` in the guard (its module imports
  `mcp_workspace_github` and `workflows.utils`).
- agent-workbench's copy of `_exceptions.py` (pinned per file, not ported).
