# Step 4 — Docs and docstrings

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_4.md`: update the docs and docstrings that name the removed `langchain-integration` job, and document the CI test setup and `MCP_CODER_GROUP_SKIP_CHECK`. One commit. Run the project's checks; all must pass.

## WHERE

- `docs/repository-setup/quality-and-security-checks.md`
- `docs/repository-setup/internal.md`
- `docs/repository-setup/README.md`
- `tests/llm/providers/langchain/test_langchain_integration.py` (module docstring)
- `tests/llm/providers/langchain/conftest.py` (`_is_installed` docstring)

## WHAT

1. `quality-and-security-checks.md`, `## CI events` table: replace the row
   `| langchain-integration, coverage | — | ✅ | main push only | Calls real LLM APIs; ... |`
   with `| coverage | — | ✅ | main push only | Combines the test jobs of its own run; updates the badge on main |`.
2. `quality-and-security-checks.md`, `## Tests` section — replace its body with:
   - pytest jobs `unit-tests` and `integration-tests` in `ci.yml`, split by markers (`pyproject.toml` `[tool.pytest.ini_options]`), on every event;
   - `unit-tests` excludes every registered `*integration` marker (the filter in `.claude/CLAUDE.md`, same as `test@quick`);
   - `integration-tests` selects the groups needing only local tools: `git_integration`, `install_integration`, `mlflow_integration`, `setup_integration`, `textual_integration`, `hub_ui_integration` (offscreen Qt), `toolkit_integration`, `crash_logging_integration`;
   - external groups (`claude_cli_integration`, `copilot_cli_integration`, `langchain_integration`, `llm_integration`, `jenkins_integration`) run in the weekly Jenkins job (MarcusJellinghaus/AutoRunner#99); `hub_probe_integration` is manual (real user data, `MCP_CODER_HUB_PROBE=1`);
   - every pytest step runs with `-rfEs` (failures, errors and skip reasons in the log); JUnit XML is uploaded as `unit-tests-results` / `integration-tests-results`, also when tests fail;
   - `tests/test_ci_markers.py` fails when a registered `*integration` marker is selected by no `ci.yml` job and isn't on its allow-list, or isn't excluded by the `unit-tests` filter;
   - `MCP_CODER_GROUP_SKIP_CHECK=1`: the run fails when a registered `*integration` marker named in `-m` (not after `not`) had no passed or failed test — all skipped, or none collected. Set on the `integration-tests` step; AutoRunner#99 sets it in its Windows stages. Off by default, so local runs where whole groups skip stay green.
3. `internal.md`, "Internal CI Workflows" table: delete the `.github/workflows/langchain-integration.yml` row.
4. `README.md`: delete the `.github/workflows/langchain-integration.yml` row of the file table.
5. `test_langchain_integration.py` docstring: replace "For CI secrets configuration see .github/workflows/langchain-integration.yml." with "They run in the weekly Jenkins job (MarcusJellinghaus/AutoRunner#99), not on push."
6. `conftest.py` `_is_installed` docstring: replace "That is what wedged the ``langchain-integration`` CI job, whose graph-level tests need the real adapter and ``langchain_core``." with "That breaks the graph-level tests, which need the real adapter and ``langchain_core``."

## HOW

- Docs describe the current state only; no "changed"/"removed"/issue-history wording.
- Keep the existing link style of `quality-and-security-checks.md` (relative links to `ci.yml`, `pyproject.toml`; add one to `tests/test_ci_markers.py`).
- Check that no other file still names `langchain-integration` (search the repo; `pr_info/` excluded).

## TESTS

None (docs and docstrings only).

## DATA

None.
