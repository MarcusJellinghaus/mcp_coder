# review-plan review log 1

## Round 1 — 2026-12-04

**Findings**:

pr_info/steps/step_5.md:35 — high — The "Quiet fallback" pattern names `_exceptions.py`'s module-level vendor SDK error tuples as its example. The issue comment of 2026-12-04 forbids this: those imports cost ~3.7 s at startup and a follow-up issue will make them lazy. Describe the pattern without naming a module, or say vendor probes are resolved lazily at the point of use.
pr_info/steps/step_1.md:96 — medium — The test list covers only the three `*_backend_import_error` tests (`match="pip install"`). It misses `test_langchain_coverage_gaps.py::test_openai_import_error_message_mentions_langchain`, which matches `r"mcp-coder\[langchain\]"`. That pattern cannot match `mcp-coder[langchain-openai]`, so the test fails after step 1. Update it to match `mcp-coder\[langchain-openai\]`.
pr_info/steps/step_2.md:103 — low — `test_verify_integration.py::test_langchain_backend_warn_when_unrecognized_backend_claude_active` asserts `"-> pip install" not in output` across the whole output. After step 2, the ENVIRONMENT `mcp-tools-py` row and the skipped-MCP-server rows also print `-> pip install "…"` hints, so this test now depends on what is installed in the test environment. Narrow the assertion to the readiness hint, e.g. `"needed for --llm-method langchain" not in output`.

**Decisions**:

tasks

- In pr_info/steps/step_5.md:35, rewrite the "Quiet fallback" pattern so it no longer cites `_exceptions.py`'s module-level vendor SDK error tuples as the example. Either describe the pattern without naming a module, or say vendor probes are resolved lazily at the point of use. The 2026-12-04 issue comment says those imports are slow and will become lazy.
- In pr_info/steps/step_1.md (test list near line 96), add `test_langchain_coverage_gaps.py::test_openai_import_error_message_mentions_langchain`. Tell the implementer to change its regex from `r"mcp-coder\[langchain\]"` to `r"mcp-coder\[langchain-openai\]"` so it matches the new install hint.
- In pr_info/steps/step_2.md (near line 103), add an instruction to narrow the assertion in `test_verify_integration.py::test_langchain_backend_warn_when_unrecognized_backend_claude_active`. It should check only the readiness hint, e.g. `"needed for --llm-method langchain" not in output`, instead of `"-> pip install" not in output`. Other rows now also print pip install hints, so the current check depends on what is installed in the test environment.

**Changes**:

applied
applied
applied
applied
