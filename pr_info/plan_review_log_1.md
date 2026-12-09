# review-plan review log 1

## Round 1 — 2026-12-09

**Findings**:

Review done. The plan meets the issue's requirements, the two steps are in the right order, and the counts I checked are correct (21 patch sites, 18 moved tests). One check instruction cannot pass as written, and there are three minor issues:

pr_info/steps/step_1.md:45 — medium — The leftover search must "return no matches", but it runs over the whole repo, and `pr_info/steps/*.md` contain `_AUTH_FAIL_RE`, `_clean_jenkins_message` and `_http_error_hint`, so the check can never pass. Limit it to `src/` and `tests/`, for example with a `glob` per directory.
pr_info/steps/step_2.md:113 — low — Same scope problem: `_ENV_NAMES`, `test_client_credentials` and `client\.get_jenkins_config` all appear in the `pr_info/` plan files. Limit the search to `src/` and `tests/`.
pr_info/steps/step_2.md:95 — low — Wrong count. After `TestCreateJenkinsClient` moves out, `test_credentials.py` keeps 4 `f"{_CLIENT}.get_jenkins_config"` patches (current lines 79, 86, 95, 110), not 5.
pr_info/steps/step_1.md:40 — low — `move_symbol` rewrites call sites in tests that import a moved name to `module.name(...)` (epic #1629 "Cross-cutting" note). That applies to `TestHttpErrorHint` here and to `TestGetJenkinsConfig` and the credentials tests in step 2 (`step_2.md:82`). The test instructions only rewrite import headers and never say to turn these back into plain names inside the moved class bodies.

**Decisions**:

tasks

- pr_info/steps/step_1.md:45 — scope the leftover search for `_AUTH_FAIL_RE`, `_clean_jenkins_message` and `_http_error_hint` to `src/` and `tests/` (e.g. one `search_files` call with a glob per directory), so the plan files under `pr_info/` cannot match and the 'no matches' check can pass.
- pr_info/steps/step_2.md:113 — scope the leftover search for `_ENV_NAMES`, `test_client_credentials` and `client\.get_jenkins_config` to `src/` and `tests/` the same way.
- pr_info/steps/step_2.md:95 — change the count of `f"{_CLIENT}.get_jenkins_config"` patches left in `test_credentials.py` after `TestCreateJenkinsClient` moves out from 5 to 4.
- pr_info/steps/step_1.md:40 and pr_info/steps/step_2.md:82 — add an instruction: after `move_symbol`, change call sites that it rewrote to `module.name(...)` back to plain imported names inside the moved test classes (`TestHttpErrorHint` in step 1; `TestGetJenkinsConfig` and the credentials tests in step 2), and check the import headers match.

**Changes**:

applied
applied
applied
applied
applied

## Round 2 — 2026-12-09

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
