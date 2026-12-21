# review-implementation review log 1

## Round 1 — 2026-12-21

**Findings**:

tests/external_config_checks.py:156 — medium — `ask_copilot_cli` always sets `stderr`. When the CLI writes nothing to stderr, the value is only `"Stream file: <cwd>/logs/copilot-sessions/..."`, and that file is inside the `TemporaryDirectory`, which is deleted before the failure is reported. `exc.output` (stdout, where the CLI prints its JSONL) is dropped. So a Copilot login failure can produce a check-test message that names nothing and points to a missing file. The issue requires the raw CLI error. Fix: include `exc.output`, or set `logs_dir` to a directory that persists.
tests/external_config_checks.py:134 — low — Same lost detail for Claude when the failure is not mapped to `LLMAuthError`: the stream file pointer is inside the deleted temporary `cwd`.
tests/llm/providers/langchain/test_langchain_integration.py:22 — low — Imports the private `_missing_langchain_credentials` from another module. It is now a shared helper with two callers, so give it a public name (e.g. `missing_langchain_credentials`).
tests/external_config_checks.py:105 — low — The mcp-workspace detection (lines 105-110) and the `.mcp.json` detection (lines 111-114) copy `_find_mcp_workspace` (`test_langchain_integration.py:78`) and `TestMcpServerIntegration._find_mcp_config` (`test_mcp_health_check.py:430`) instead of being shared. The issue's approach is that the skip helpers use the `missing_*` helpers. As written, the skip and fail paths can drift apart.

**Decisions**:

tasks

- tests/external_config_checks.py:156 — In the Copilot check, include `exc.output` (stdout with the CLI's JSONL) in the failure message alongside stderr. Alternatively, point `logs_dir` at a directory that outlives the `TemporaryDirectory`. Either way, a Copilot login failure must report the raw CLI error, not just a pointer to a deleted stream file.
- tests/external_config_checks.py:134 — In the Claude check, when the failure is not mapped to `LLMAuthError`, make the message carry the raw CLI error or output itself. It must not rely on a stream-file path inside the deleted temporary `cwd`. Use the same approach as the Copilot fix.
- Rename `_missing_langchain_credentials` to a public name (e.g. `missing_langchain_credentials`) and update every caller, including `tests/llm/providers/langchain/test_langchain_integration.py:22`.
- tests/external_config_checks.py:105-114 — Move the mcp-workspace detection and the `.mcp.json` detection into shared `missing_*` helpers. Use those helpers both in external_config_checks.py and in the skip paths: `_find_mcp_workspace` in `test_langchain_integration.py:78` and `TestMcpServerIntegration._find_mcp_config` in `test_mcp_health_check.py:430`. The skip and fail paths must not keep separate copies of the logic.

**Changes**:

applied
applied
applied
applied
applied — the shared helpers are find_mcp_workspace() and find_mcp_config(), returning Path | None rather than being named missing_. The skip paths need the actual path, and a list[str] can't carry it. missing_langchain_config, _find_mcp_workspace and TestMcpServerIntegration._find_mcp_config all call them now, and the messages are the shared constants MCP_WORKSPACE_MISSING and MCP_CONFIG_MISSING.

## Round 2 — 2026-12-21

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
