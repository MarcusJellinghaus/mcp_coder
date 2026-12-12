# Step 6 — Split `tests/jenkins_operations/test_diagnostics.py` (55 tests) + final acceptance checks

## LLM prompt
> Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_6.md`).
> Do a pure move of whole top-level statements by hand, following the "Method used in every
> step" in the summary. Change nothing inside a moved statement. Then run the issue's final
> acceptance checks listed below. Finish with everything passing, as one commit.

## Preconditions
- Collect-only on `tests/jenkins_operations/test_diagnostics.py` must report 55 tests before
  you edit anything. If it reports a different number, write one line to
  `pr_info/.blocked.txt` and stop.
- `tests/jenkins_operations/conftest.py` must already define `BASE_URL`, `FIXTURE_ERROR` and
  `_response`, and must not define `_session` yet. The `BASE_URL` and `FIXTURE_ERROR`
  assignment statements and the `_response` function must match the local copies in
  `test_diagnostics.py`; the comments above them may differ. Issue #1780 may edit this conftest. If either condition does not
  hold, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- Modify `tests/jenkins_operations/conftest.py`: add `_session`.
- Modify `tests/jenkins_operations/test_diagnostics.py`.
- Create `tests/jenkins_operations/test_diagnostics_404.py`.
- Modify `tests/jenkins_operations/test_client_artifacts.py`: one word in its module
  docstring.

## WHAT
**Moves to `conftest.py`**, verbatim, placed directly after `_response`. Keep it separate from
`_mock_jenkins`.
```python
def _session(responses: dict[str, MagicMock | Exception]) -> Session:
    """Build a Session double whose get() is keyed by absolute URL."""
```
Add the imports it needs to the conftest by hand: `cast` (from `typing`, next to `Any`),
`Mock` (from `unittest.mock`, next to `MagicMock`) and `from requests import Session`.

**Moves to `test_diagnostics_404.py`:** `class TestDiagnose404`, `class TestDiagnoseBuild404`,
`class TestDiagnoseArtifact404`.

**Stays in `test_diagnostics.py`:** `FIXTURE_DIR`, the `access_denied_html` fixture
(`fixture_access_denied_html`), `TestExtractJenkinsError`, `TestJobUrlPath`,
`TestJobPathFromBuildUrl`, `TestProbe`, `TestDiagnose403`, `TestHttpErrorHint`. Keeping the
fixture here keeps the `vulture_whitelist.py` comment for `access_denied_html` valid.

**Dropped from `test_diagnostics.py`:** the local `BASE_URL`, `FIXTURE_ERROR` (with its
comment line) and `_response`. They are equivalent to the conftest ones: the assignments
and `_response` match (the comments may differ).

## HOW
- Imports from the conftest, matching the style of the `test_client_*` files:
  - `test_diagnostics.py`: `from .conftest import BASE_URL, FIXTURE_ERROR, _response, _session`
  - `test_diagnostics_404.py`: `from .conftest import BASE_URL, _response, _session`. Do not
    import `FIXTURE_ERROR` here: it would be unused (ruff F401).
- Docstring of the new file: `"""Tests for the Jenkins 404 diagnostics (job, build and artifact).

  No network: every probe runs against a ``Mock(spec=Session)`` whose ``get()``
  is keyed by URL.
  """`
- The docstring of `test_diagnostics.py` stays as it is.
- In the docstring of `test_client_artifacts.py`, change "the 404 diagnosis by
  ``test_diagnostics.py``" to "the 404 diagnosis by ``test_diagnostics_404.py``". Change
  only the file name.
- Imports of the two test files: copy the original import block into the new file. Then run
  `run_ruff_fix(select=["F401"], target_directories=["tests/jenkins_operations"])` and the
  formatter.
- Under `tests/`, only the four files of this step may change (`pr_info/` is ignored). If any
  other file under `tests/` changed, write one line to
  `pr_info/.blocked.txt` and stop.

## ALGORITHM
```
move _session (verbatim) into conftest.py after _response; add cast, Mock, Session imports
create test_diagnostics_404.py: docstring + imports + the three 404 classes
in test_diagnostics.py: drop local BASE_URL/FIXTURE_ERROR/_response/_session, import from .conftest
fix the docstring file name in test_client_artifacts.py; ruff F401 fix + format
collect-only over the 2 files == 55, else write one line to pr_info/.blocked.txt and stop
```

## Final acceptance checks (required by the issue; run once, in this step)
1. Run `check_file_size(max_lines=650)`. None of the 6 originals or the 9 new files may
   appear in the result.
2. Run collect-only over all 15 files. The total must be 308 (31 + 18 + 76 + 34 + 94 + 55).
3. Run the full unit suite, then mypy, ruff, pylint, vulture, lint-imports and tach. All must
   pass.
4. Read the compact diff against the base branch (`mcp__mcp-workspace__git` with `diff`,
   `pathspec=["tests/"]`; `pr_info/` is not part of this check). Only
   moves, imports, the new module docstrings, the `test_set_status.py` docstring bullet, the
   `test_client_artifacts.py` file name, the conftest `_session` move, the removal of the
   local `BASE_URL`, `FIXTURE_ERROR` and `_response` from `test_diagnostics.py`, the
   intentional copy of `full_labels_config` (step 2) and the intentional copy of
   `MALFORMED_TOML` (step 5) may remain. If
   anything else shows, write one line to `pr_info/.blocked.txt` and stop.

## DATA
- Test count after the step: `test_diagnostics.py` + `test_diagnostics_404.py` = 55.
- Expected sizes: about 370 and 290 lines. The conftest grows by about 15 lines.
