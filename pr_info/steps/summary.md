# Summary — #1650: stop running pylint after every change

## Goal

Automated sessions run pylint after every sub-task. About 96% of those runs find nothing, and together they take ~20% of mcp_coder's LLM session time. After this change:

- **Per change:** mypy, ruff and pytest.
- **pylint runs** in the `implement_final` gate and in `mcp-coder rebase` (both `check@standard`), and in CI.
- **The model runs pylint only** when one of those reports a pylint finding, or when the issue or the user asks for it. A check list in a plan step or tracker sub-task does not count as asking.

## Architectural / design changes

None in code. The change is to wording only, in the places that tell the model which checks to run:

| Layer | Carries | Change |
|---|---|---|
| Workflow prompts (`prompts.md`) | Tool-neutral workflow instructions | Plan and tracker prompts: don't list individual check tools in steps or sub-tasks. CI Fix prompt: "all checks the project's rules ask for per change" instead of "all of them". |
| Repo rules (`.claude/CLAUDE.md`) | This repo's tool names and when to run them | Per-change list becomes mypy, ruff, pytest, plus a pylint rule |
| Deployed knowledge base (`.claude/knowledge_base/python.md`) | Python tool mapping for any repo | pylint stays under Checks, plus a generic "not per change" rule |
| Docs | Description | Where pylint runs |

Design rules kept:
- `prompts.md` stays tool-neutral. Tool names live only in CLAUDE.md and `python.md`.
- `python.md` is deployed to other repos, so its new text has no mcp-coder names and no `docs/` or `tools/` paths.

Unchanged:
- `DEFAULT_BINDINGS` in `src/mcp_coder/utils/toolkit_runner.py` (`implement_final` and `rebase` already run `check@standard` = mypy + pylint)
- CI workflows
- `.claude/settings*.json`
- `docs/architecture/enforcement.md`
- the quality doc's Architecture section
- the pytest wording in CLAUDE.md (#1654 rewrites it next)

## Files modified

| File | Step |
|---|---|
| `tests/prompts/test_workflow_prompt_text.py` | 1 |
| `src/mcp_coder/prompts/prompts.md` | 1 |
| `.claude/CLAUDE.md` | 2 |
| `.claude/knowledge_base/python.md` | 2 |
| `docs/architecture/architecture.md` | 2 |
| `docs/repository-setup/quality-and-security-checks.md` | 2 |

No files are created and none are deleted.

## Steps

1. Prompt wording plus prompt-text tests (TDD).
2. Rules and docs wording (CLAUDE.md, `python.md`, two docs). No new tests; the existing deploy-neutrality tests cover `python.md`.
