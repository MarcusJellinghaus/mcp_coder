# Step 5 — Docs: import patterns, stale lines, `python.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_5.md`.
> Documentation-only change. Run pytest (unit marker filter from the summary; it includes
> `tests/cli/commands/test_init_deployed_neutral.py`), pylint, mypy, lint-imports, vulture and
> deptry; all must pass. Run `run_format_code`, then make exactly one commit.

## WHERE

- `docs/configuration/optional-dependencies.md`
- `docs/architecture/architecture.md`
- `.claude/knowledge_base/python.md`

## WHAT

### `optional-dependencies.md`

Table fixes:
- `langchain-base` row: `langchain-core + MCP adapters + langgraph + httpx — **shared runtime**`
  (truststore removed: it is a core dependency).
- `dev` row: `[types,test,langchain,mlflow,tui,python]` (the `langchain` meta extra = all four
  providers) + lint/architecture tooling. Drop "except per-provider langchain splits".
- New `typecheck` row: mypy + `[types]` stubs; the CI mypy job installs it; `dev` does not include it.

New section `## Import patterns` (short, one bullet or short paragraph each):
1. **Shared modules** (imported on every run): import the optional library lazily inside the
   function, or go through an availability helper (`is_mlflow_available`,
   `_check_agent_dependencies`).
2. **Provider backend modules** imported only on the optional path: module-level
   `try`/`except ImportError` that re-raises `ImportError` with the install hint
   (`Install with: pip install "mcp-coder[langchain-<backend>]"`).
3. **Type hints only:** import under `if TYPE_CHECKING:`.
4. **Quiet fallback** (`try`/`except ImportError` without re-raise) only where degraded behaviour
   is intended. Describe it generically — do not cite `_exceptions.py`'s module-level vendor SDK
   imports as the model (they are slow at startup and will become lazy); state that such vendor
   probes should be resolved lazily, at the point of use.

Also state, briefly:
- install hints name the most specific extra; the specs live in
  `llm/providers/langchain/_product.py` (`BACKEND_EXTRAS`, `BASE_EXTRA`); mlflow and python use
  literals in `mlflow_verify.py` / `verify_sections.py`; a test checks every spec against
  `pyproject.toml`;
- import-linter keeps the langchain-family libraries inside `mcp_coder.llm.providers.langchain`.

### `architecture.md`

- Line ~64, replace "**Optional features degrade silently.** LangChain, MLflow and the TUI work
  without their extras installed." with: missing extras never break import or the default path; a
  feature selected without its extra (a LangChain backend) raises with an install hint naming the
  extra; MLflow logging falls back silently.
- Line ~148, replace "LangChain, MLflow and the TUI are extras." with: LangChain backends, MLflow
  and the Python toolkit are extras; the TUI (`textual`) is core. Keep "Absent extras must not
  break import or the default path." and the link; add that a selected backend without its extra
  raises with a hint.

### `.claude/knowledge_base/python.md`

Replace the "Avoid conditional imports" bullet. Generic wording (deployed to other repos by
`mcp-coder init`): no product name, no `docs/...` links. Suggested text:

> - **Conditional imports only for declared optional extras.** A dependency the project declares
>   as an optional extra gets a guarded import (inside the function, or `try`/`except ImportError`)
>   that raises with an install hint naming the extra. For anything else, don't add conditional
>   imports: if a dependency is missing, stop and escalate to the user rather than working around it.

## ALGORITHM / DATA

None.

## Done when

- The import patterns are documented; the stale lines are fixed; `python.md` is qualified.
- All checks (including deptry) pass; one commit.
