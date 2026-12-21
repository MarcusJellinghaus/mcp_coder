# Step 3 — Rewire `ci.yml` and add the guard test

## LLM prompt

> Read `pr_info/steps/summary.md` (items 3 and 4 of "Architectural / design changes"), then implement `pr_info/steps/step_3.md` with TDD: first the guard tests in `tests/test_ci_markers.py` (the real-files test fails against the current `ci.yml`), then the guard function, then the `ci.yml` changes until it passes. One commit. Run the project's checks; all must pass.

## WHERE

- `tests/test_ci_markers.py` — add guard function, `ALLOW_LIST`, guard tests (the file exists from step 2).
- `.github/workflows/ci.yml` — jobs `unit-tests`, `integration-tests`, `langchain-integration`, `coverage`.

## WHAT — guard

```python
REPO_DIR: Path = Path(__file__).resolve().parents[1]
_M_OPTION = re.compile(r"-m '([^']*)'")

# marker -> reason no ci.yml job selects it
ALLOW_LIST: dict[str, str] = {
    "hub_probe_integration": "manual: needs real user data and MCP_CODER_HUB_PROBE=1",
    "claude_cli_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
    "copilot_cli_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
    "langchain_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
    "llm_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
    "jenkins_integration": "weekly Jenkins job (MarcusJellinghaus/AutoRunner#99)",
}

def find_marker_wiring_problems(
    registered: set[str], workflow_text: str, allow_list: Mapping[str, str]
) -> list[str]: ...

def _registered_integration_markers() -> set[str]:
    """`_integration_markers` over pyproject.toml [tool.pytest.ini_options].markers (tomllib)."""
```

## ALGORITHM — guard

```
jobs = yaml.safe_load(workflow_text)["jobs"]; selected, unit_negated = set(), set()
for job_name, job in jobs.items(): for step in job.get("steps", []):
    for expr in _M_OPTION.findall(step.get("run", "")):
        positive, negated = _marker_terms(expr); selected |= positive
        if job_name == "unit-tests": unit_negated |= negated
problems: registered - selected - allow_list ("selected by no ci.yml job and not allow-listed"),
    allow_list - registered ("allow-listed but not registered"), allow_list & selected ("allow-listed but selected"),
    registered - unit_negated ("not excluded by the unit-tests -m filter") — each sorted, one message per marker
```

## TESTS (written first)

- Real files: `find_marker_wiring_problems(_registered_integration_markers(), (REPO_DIR / ".github/workflows/ci.yml").read_text(encoding="utf-8"), ALLOW_LIST) == []`.
- Synthetic marker: real markers + `"zzz_integration"` with the real `ci.yml` → a problem naming `zzz_integration` as selected by no job (and one for the unit-tests filter).
- Small synthetic workflow (inline YAML string, jobs `unit-tests` with `-m 'not a_integration and not b_integration'` and `integration-tests` with `-m 'a_integration'`), registered `{a_integration, b_integration}`:
  - `b_integration` reported as unwired (`not b_integration` doesn't select it);
  - with `allow_list={"b_integration": "x"}` → `[]`;
  - `allow_list={"a_integration": "x"}` → reported as allow-listed but selected;
  - `allow_list={"c_integration": "x"}` → reported as not registered;
  - unit-tests filter without `not b_integration` → reported as not excluded.

## WHAT — `ci.yml`

1. `unit-tests` run line:
   `pytest --version && pytest -m 'not git_integration and not claude_cli_integration and not copilot_cli_integration and not install_integration and not jenkins_integration and not langchain_integration and not llm_integration and not mlflow_integration and not setup_integration and not textual_integration and not hub_probe_integration and not hub_ui_integration and not toolkit_integration and not crash_logging_integration' -rfEs --cov=src/mcp_coder --cov-report= --junitxml=unit-tests.xml`
2. `unit-tests`: after "Upload coverage data", add:
   ```yaml
      # always(): the results matter most when pytest fails
      - name: Upload test results
        if: always()
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9 # v7.0.2
        with:
          name: unit-tests-results
          path: unit-tests.xml
   ```
3. `integration-tests` run step: env gains `MCP_CODER_GROUP_SKIP_CHECK: "1"`; run line:
   `pytest --version && pytest -m 'git_integration or install_integration or mlflow_integration or setup_integration or textual_integration or hub_ui_integration or toolkit_integration or crash_logging_integration' --ignore=tests/hub/ui/test_scale.py -rfEs --cov=src/mcp_coder --cov-report= --junitxml=integration-tests.xml`
4. Hub scale step: `pytest tests/hub/ui/test_scale.py -m 'hub_ui_integration' -n 0 --no-cov -rfEs --junitxml=hub-scale-tests.xml` (marker quoted so the guard's single regex sees it).
5. `integration-tests`: after the hub scale step, add the same upload step as in 2 with `name: integration-tests-results` and
   ```yaml
          path: |
            integration-tests.xml
            hub-scale-tests.xml
   ```
6. Delete the whole `langchain-integration` job (incl. its secrets env).
7. `coverage`: `needs: [unit-tests, integration-tests]`.

## HOW

- Guard imports `_integration_markers`, `_marker_terms` from `tests.conftest` (step 2); `yaml`, `tomllib`, `re`, `Mapping` from the stdlib / PyYAML (already in the `test` extra).
- Artifact names `unit-tests-results` / `integration-tests-results` must not match `coverage-data-*`.
- Leave the `ci.yml` header comment and all other jobs unchanged.

## DATA

- `find_marker_wiring_problems` → `list[str]`, one human-readable message per problem, each naming the marker; empty list = wiring OK.
