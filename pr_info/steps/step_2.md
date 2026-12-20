# Step 2 — Lazy root `__init__` and the extended startup guard

## LLM prompt

> Read `pr_info/steps/summary.md` (sections "1. Lazy root package" and
> "3. Startup guard") and this file. Implement step 2 only, test first: update the
> three test files listed below, then rewrite `src/mcp_coder/__init__.py` and update
> the "Guard" bullet in `docs/architecture/architecture.md`, until the changed
> modules' tests pass. Make one commit for this step.

## WHERE

- `src/mcp_coder/__init__.py`
- `tests/test_module_exports.py`
- `tests/test_depcheck.py`
- `tests/cli/test_startup_imports.py`
- `tests/test_package_structure.py`
- `docs/architecture/architecture.md` (section "CLI commands", bullet "Guard")

## Tests first

1. `tests/test_module_exports.py` — add one test:

   ```python
   def test_lazy_map_matches_all() -> None:
       """Every public name is lazily mapped, and every mapped name resolves."""
       import mcp_coder
       assert set(mcp_coder._LAZY_IMPORTS) == set(mcp_coder.__all__)
       for name in mcp_coder.__all__:
           assert getattr(mcp_coder, name) is not None, name
   ```

   The existing tests stay as they are.
2. `tests/test_depcheck.py` — rewrite `test_guard_precedes_heavy_imports`. The guard
   must still run before anything that could import a heavy module, so its position
   must come before both `if TYPE_CHECKING` and `def __getattr__` in the
   `__init__.py` source (both must be found). Keep the string-search style, and
   update the docstring to say why: once the root is lazy, the only package imports
   left are the `TYPE_CHECKING` block and the `__getattr__` resolver.
3. `tests/cli/test_startup_imports.py`
   - In `_PROBE`, print every module name: `sorted(sys.modules)` instead of the
     `mcp_coder.` filter. In `test_light_invocation_imports`, filter `mcp_coder.*`
     names locally for the existing assertions.
   - Add a `blocked` parameter to the parametrize table:
     - `--version`: `("langchain_core", "google.genai", "openai", "anthropic", "httpx", "mcp_workspace.checks.branch_status")`
     - `--help`: `()`
     - `check file-size --help`: `("langchain_core", "google.genai", "openai", "anthropic", "httpx")`
   - Assert that no loaded module `m` has `m == b or m.startswith(b + ".")` for any `b` in `blocked`.

## WHAT

`src/mcp_coder/__init__.py`, in this order:

1. The module docstring (unchanged).
2. The `_depcheck` guard try/except (unchanged, and still the first statement).
3. `import importlib` and `from typing import TYPE_CHECKING, Any`.
4. `if TYPE_CHECKING:` — the current `from .x import …` lines, moved here unchanged.
5. `__version__` try/except (unchanged).
6. `__all__` (unchanged literal list).
7. `_LAZY_IMPORTS: dict[str, str]` — name → relative module:

   | Names | Module |
   |---|---|
   | `prompt_llm` | `.llm.interface` |
   | `serialize_llm_response`, `deserialize_llm_response` | `.llm.serialization` |
   | `LLMResponseDict`, `LLM_RESPONSE_VERSION` | `.llm.types` |
   | `find_claude_executable`, `verify_claude_installation` | `.llm.providers.claude.claude_executable_finder` |
   | `execute_command`, `execute_subprocess`, `CommandResult`, `CommandOptions` | `.utils.subprocess_runner` |
   | `CommitResult`, `commit_all_changes`, `commit_staged_files`, `get_full_status`, `git_push`, `is_git_repository` | `.mcp_workspace_git` |
   | `IssueManager`, `IssueData`, `CommentData`, `LabelData` | `.mcp_workspace_github` |
   | `get_prompt`, `validate_prompt_markdown`, `validate_prompt_directory` | `.prompt_manager` |
   | `verify_claude` | `.llm.providers.claude.claude_cli_verification` |
   | `verify_langchain` | `.llm.providers.langchain.verification` |
   | `verify_mlflow` | `.llm.mlflow_verify` |
   | `generate_commit_message_with_llm` | `.workflow_utils.commit_operations` |
   | `collect_branch_status` | `.checks.branch_status` |

8. `def __getattr__(name: str) -> Any:` with a docstring (Returns / Raises), in the
   style of `workflow_utils/__init__.py`.

Remove the `# isort: skip_file` line and the comment paragraph that explains it.
In the guard's comment, replace "the heavy imports below" with wording that
fits the lazy root (it must run before any submodule import).

## ALGORITHM

```
__getattr__(name):
    module = _LAZY_IMPORTS.get(name)
    if module is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(importlib.import_module(module, __name__), name)
    globals()[name] = value          # later lookups skip __getattr__
    return value
```

## HOW

- `importlib` is stdlib and cheap, so it stays a top-level import.
- `from mcp_coder import x`, `mcp_coder.x` and `hasattr(mcp_coder, "x")` all go
  through `__getattr__`. `importlib.reload(mcp_coder)` (used in
  `test_init_guard_fails_open`) keeps working: values already cached in `globals()` survive.
- No `__dir__`, and no module `__getattr__` anywhere else.
- `tests/test_package_structure.py`: in `INIT_EXCEPTIONS["mcp_coder/__init__.py"]`,
  add `"def __getattr__"` next to `"try"`. Replace the entry's reason, which still
  says "guard must run before the heavy imports", with one that describes the
  lazy PEP 562 `__getattr__` (plus the guard and `__version__` fallback). Add a
  synthetic `root-getattr` case to `test_checker_on_synthetic_source`
  (`_DEF_GETATTR`, `_ROOT`, `True`), modelled on `workflow-utils-getattr`.
- `docs/architecture/architecture.md`, bullet "Guard": add that `--version` and
  `check file-size --help` also load no LangChain or vendor SDK (`langchain_core`,
  `google.genai`, `openai`, `anthropic`, `httpx`), and that `--version` doesn't load
  `mcp_workspace.checks.branch_status`.

## DATA

- `_LAZY_IMPORTS: dict[str, str]` — 29 entries, keys equal to `__all__`.
- `__getattr__` returns the resolved object, or raises `AttributeError`.

## Precondition

The new `check file-size --help` assertions assume the command's own import chain
(`cli.commands.check_file_sizes`, `utils/__init__`, `mcp_workspace.checks`) loads
none of the blocked modules once the root is lazy. If, with the root `__init__`
done, that case still loads a blocked module, write one line to
`pr_info/.blocked.txt` naming the module and the importer that pulls it in, and stop.

## Done when

- `python -m mcp_coder --version` and `check file-size --help` pass the block lists.
- `from mcp_coder import <name>` works for every name in `__all__`.
- The changed modules' tests and the project's checks pass.
