# Issue #1979 — Automated rebase: run only the unit tests, let CI cover the integration groups

## Goal

The automated (LLM) rebase in this repo runs `check@standard` + `test@quick`
instead of `test@unattended`. When the regression-fix LLM re-runs tests, it
runs only the failing tests and the tests of the code it changed. Build #4615
spent 13 of 17 test minutes in the integration groups; CI runs those groups
after the push, and a red PR goes to `fix-ci`.

## Architectural / design changes

- **No code logic changes.** The binding mechanism already supports a
  per-repo override: `load_toolkit_config` merges
  `[tool.mcp-coder.toolkit.bindings]` over `DEFAULT_BINDINGS`. This repo uses
  that override; the defaults (and so other repos) stay unchanged.
- **Side effect in this repo, intended:** `_marker_filter_text`
  (`workflow_steps/rebase/prompt.py`) returns `""` for automated runs, because
  the `rebase_automated` binding no longer requests `test@unattended`. That
  branch is already covered by existing tests.
- **Prompt:** one static, toolkit-neutral, conditional sentence in the
  "Rebase Regression Fix" template, right after `[test_filter]`. It is static
  text, not Python-rendered, so it needs no new code path. The conditional
  wording ("when ... the checks let you select them") keeps it consistent with
  exact command grants and with the no-grants text ("You cannot re-run the
  checks"). It applies to the manual `mcp-coder rebase` and to other repos too.
- The first line of the prompt is unchanged
  (`tools/workflow_timing/_llm_timing_common.py` matches it).

## The prompt sentence (exact wording)

```
When you re-run tests and the checks let you select them, run only the failing tests and the tests of the code you changed, not the full test suite, even if the project's rules ask for it.
```

Constraints it meets: tests only (not lint/type checks); "the code you
changed", not "the changed code"; explicit override of the project's rules;
no "CI re-runs everything" reason; no tool names (passes
`tests/prompts/test_prompts_toolkit_neutral.py`).

## Files modified

| File | Change |
|------|--------|
| `tests/workflow_steps/rebase/test_prompt.py` | one constant + two asserts in existing tests |
| `src/mcp_coder/prompts/prompts.md` | one sentence in "Rebase Regression Fix" |
| `pyproject.toml` | new `[tool.mcp-coder.toolkit.bindings]` table with `rebase_automated` |

No files or folders are created besides these plan files.

## Not changed

- `DEFAULT_BINDINGS`, the `rebase` binding (manual rebase), `_marker_filter_text`,
  `_check_tool_texts`, docs (they describe the defaults, which stay correct).

## Steps

1. Prompt sentence, pinned by tests (TDD).
2. `rebase_automated` binding in `pyproject.toml`.
