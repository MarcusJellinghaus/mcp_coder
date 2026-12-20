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
