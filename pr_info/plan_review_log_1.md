# review-plan review log 1

## Round 1 — 2026-12-20

**Findings**:

pr_info/steps/step_2.md:16 — high — `tests/test_package_structure.py` is missing from WHERE (and from the summary.md:67-84 file table). Its `INIT_EXCEPTIONS["mcp_coder/__init__.py"]` allows only `{"try"}`, so the new `def __getattr__` in the root `__init__` makes `test_init_files_follow_content_rule` fail. Step 2 must add `"def __getattr__"` to the root entry and update its reason, which still says "guard must run before the heavy imports". It should also add a synthetic `root-getattr` case to `test_checker_on_synthetic_source`, like the `workflow-utils-getattr` case.
pr_info/steps/step_1.md:84 — low — `.importlinter:347-348` (comment on the `langchain_vendor_sdk_isolation` contract) still names "the vendor error probes in _exceptions.py" as an allowed vendor-SDK import. After step 1, `_exceptions.py` imports no vendor SDK, so the comment is stale. The wildcard `ignore_imports` still match other modules, so only the comment needs updating. Add that to step 1's HOW.

**Decisions**:

tasks

- In pr_info/steps/step_2.md WHERE (and the summary.md file table at lines 67-84), add tests/test_package_structure.py. In step 2's HOW, say to add "def __getattr__" to INIT_EXCEPTIONS["mcp_coder/__init__.py"] next to "try". Also say to change that entry's reason, which still says "guard must run before the heavy imports", to describe the lazy __getattr__. Also say to add a synthetic root-getattr case to test_checker_on_synthetic_source, modelled on the workflow-utils-getattr case.
- In pr_info/steps/step_1.md HOW, add a task: update the comment on the langchain_vendor_sdk_isolation contract at .importlinter:347-348 so it no longer names the vendor error probes in _exceptions.py as an allowed vendor-SDK import. Leave the ignore_imports entries unchanged.

**Changes**:

applied
applied
applied

## Round 2 — 2026-12-20

**Findings**:

`pr_info/steps/step_1.md:36` — medium — The new `TestSdkProbe` test only covers `openai_auth_errors()`, so a mistake in the other three lookups would go unnoticed. One example is a typo in the `"google.genai.errors"` key, which would always return `()` and quietly turn Gemini auth errors into connection errors. Another is `connection_errors()` losing `ConnectionError` when httpx is missing or mocked. Every existing test patches these functions out, so nothing else would catch either case. Fix: parametrize the probe test over all four functions and their keys (`httpx`, `openai`, `anthropic`, `google.genai.errors`), and assert that `connection_errors()` returns exactly `(ConnectionError,)` when `httpx` is `None`, a `MagicMock`, or absent.

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 36), extend the TestSdkProbe test plan. Parametrize it over all four probe functions and their sys.modules keys: connection_errors/httpx, openai_auth_errors/openai, anthropic auth/anthropic, and gemini auth/google.genai.errors. Each case should check that the function returns the real classes when the module is loaded and () when it is not. Also add a case asserting that connection_errors() returns exactly (ConnectionError,) when sys.modules['httpx'] is None, a MagicMock, or absent.

**Changes**:

applied
applied

## Round 3 — 2026-12-20

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
