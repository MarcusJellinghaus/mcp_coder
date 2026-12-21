# Quality and Security Checks

Which automated checks run on mcp-coder itself, and why. It doubles as a reference setup for
your own Python repository: the MCP tools in the table come from mcp-tools-py and work on any
repo, while the config files, CI jobs and issue numbers are mcp-coder's. Details stay in the
linked config files, docs and issues.

## Overview

| Area | Tool(s) | Why | MCP tool | Links |
|---|---|---|---|---|
| [Lint](#lint) | ruff, `C901` | Catch bugs, style and docstring gaps in one fast pass | `run_ruff_check` | [`pyproject.toml`](../../pyproject.toml), [`ci.yml`](../../.github/workflows/ci.yml), #1164–#1172, #1175, #1883 |
| [Formatting](#formatting) | ruff format, ruff `I` | One tool for layout and import order | `run_format_code` | [`pyproject.toml`](../../pyproject.toml), [`ci.yml`](../../.github/workflows/ci.yml), #1175 |
| [Types](#types) | mypy strict | Catch type errors, including breaks from upstream packages | `run_mypy_check` | [`pyproject.toml`](../../pyproject.toml), [`ci.yml`](../../.github/workflows/ci.yml), [`upstream-compat-check.yml`](../../.github/workflows/upstream-compat-check.yml) |
| [Pylint](#pylint) | pylint | Errors and warnings ruff does not cover | `run_pylint_check` | [`pyproject.toml`](../../pyproject.toml), [`ci.yml`](../../.github/workflows/ci.yml) |
| [Architecture](#architecture) | import-linter, tach, vulture, pylint `R0401` | Keep module boundaries, no cycles, no dead code | `run_lint_imports_check`, `run_tach_check`, `run_vulture_check` | [`.importlinter`](../../.importlinter), [`tach.toml`](../../tach.toml), [`ci.yml`](../../.github/workflows/ci.yml), [`python.md`](python.md#architecture-enforcement), [`enforcement.md`](../architecture/enforcement.md) |
| [File size](#file-size) | `mcp-coder check file-size` | Small files fit an LLM's context window | `check_file_size` | [`.large-files-allowlist`](../../.large-files-allowlist), [`ci.yml`](../../.github/workflows/ci.yml), [`repo.md`](repo.md#file-size-management), [`enforcement.md`](../architecture/enforcement.md) |
| [Dependencies](#dependencies) | deptry, Dependabot | Declared dependencies match imports; stay current | `run_deptry_check`; Dependabot — | [`pyproject.toml`](../../pyproject.toml), [`dependabot.yml`](../../.github/dependabot.yml), [`python.md`](python.md#dependency-declaration-hygiene), [`enforcement.md`](../architecture/enforcement.md), #1176 |
| [Coverage](#coverage) | pytest-cov, diff-cover | Show what tests reach, without gating | `run_pytest_check` | [`ci.yml`](../../.github/workflows/ci.yml), [`github.md`](github.md#coverage-badge), #1178 |
| [Security scanning](#security-scanning) | ruff `S`, `PLE2502`, CodeQL, OpenSSF Scorecard | Find insecure code and supply-chain risks | `run_ruff_check`; CodeQL/Scorecard — | [`pyproject.toml`](../../pyproject.toml), [`scorecard.yml`](../../.github/workflows/scorecard.yml), #1170, #1177 |
| [Tests](#tests) | pytest | Behaviour stays correct | `run_pytest_check` | [`pyproject.toml`](../../pyproject.toml), [`ci.yml`](../../.github/workflows/ci.yml) |
| [Repo hygiene](#repo-hygiene) | CI job, `tools/check_*.py` | Keep scratch files, URL deps and forbidden calls out; flag sensitive-file changes | — | [`ci.yml`](../../.github/workflows/ci.yml), [`check_no_url_deps.py`](../../tools/check_no_url_deps.py), [`check_forbidden_calls.py`](../../tools/check_forbidden_calls.py) |
| [Repo settings](#repo-settings) | `mcp-coder verify` | Report whether GitHub security features are on; `main` has no required checks | — | [`github.md`](github.md#repo-security-configuration-checks), #1179, #1180, #1294 |
| [Badges](#badges) | README badges | Check state visible at a glance | — | [`github.md`](github.md#readme-badges), #1291 |

## Principles

- Every enabled or rejected choice has a recorded reason, in the config comment or its issue.
- A rule that starts firing later is either fixed or ignored with a reason. It is never
  suppressed silently.

## Tool support

- **mcp-tools-py** runs the checks locally: `run_ruff_check`, `run_ruff_fix`,
  `run_pylint_check`, `run_mypy_check`, `run_pytest_check`, `run_vulture_check`,
  `run_lint_imports_check`, `run_tach_check`, `run_deptry_check`, `run_format_code`.
- **mcp-workspace** reads CI and PR status (`check_branch_status`, `github_pr_view`), so the
  LLM can review CI results and failure logs after a push. It also provides `check_file_size`.
- **Gaps** (bash, mcp-coder CLI or CI only): the [Repo hygiene](#repo-hygiene)
  scripts, CodeQL, Scorecard, Dependabot, `mcp-coder verify`.

## CI events

Which [`ci.yml`](../../.github/workflows/ci.yml) job runs on which event. First-line checks run
on feature-branch push: they catch most errors early. Backup checks run on the PR: rarely
triggered, or redundant with earlier gates. Every check runs at least once before merge (#1354).

| Job | Feature push | PR | Main push / dispatch | Why |
|---|---|---|---|---|
| ruff-format, ruff, mypy, file-size, no-url-deps, forbidden-calls, vulture, import-linter | ✅ | — | ✅ | First-line: no automated gate before CI (`implement` runs the `implement_task` / `implement_final` bindings — mypy and ruff per task; mypy, ruff and fast pytest at the end, as a gate — and ruff-format on commit); the push run covers the PR |
| unit-tests, integration-tests | ✅ | ✅ | ✅ | Every event: `coverage` needs them in the PR run; integration markers are excluded locally |
| pylint | ✅ | — | ✅ | First-line: no local gate runs it (#1860); ruff is the main linter (#1163) |
| tach, deptry | — | ✅ | ✅ | Backup: rarely triggered |
| vscodeclaude-template-install | — | ✅ | ✅ | Backup: its inputs (installer, `pyproject.toml`, sibling HEADs) rarely change |
| check-forbidden-folders | — | ✅ | — | `pr_info/` is allowed on branches, not in a merge |
| check-sensitive-files | — | ✅ | — | Advisory, PR diff only: warns, never fails on findings |
| coverage | — | ✅ | main push only | Combines the test jobs of its own run; updates the badge on main |

## Lint

ruff, with rule groups chosen in #1164–#1172 (`TRY` rejected, #1172), plus `D` (Google
convention), `PLE` and `PLW` (not `PL` as a whole: it would enable `PLR`; pylint `W0603` is
owned by ruff `PLW0603`), `PLC0415` (function-local imports need a `noqa` reason),
`C901` (McCabe complexity, limit 15, chosen over radon / xenon in #1844; existing hits
carry `# noqa: C901  # complexity baseline, <issue>` naming the issue that removes it, #1883)
and `I` (#1175). Gotcha: `explicit-preview-rules = true`, so preview rules fire only when
selected by exact code; a bare `DOC` prefix enforces nothing.
CI job `ruff`. See [`pyproject.toml`](../../pyproject.toml) `[tool.ruff.lint]`.

## Formatting

`ruff format` plus ruff `I` replaced black and isort (#1175): one tool, no two sorters
disagreeing. CI jobs `ruff-format` (format) and `ruff` (import order), both over `src`,
`tests` and `tools`. See [`ci.yml`](../../.github/workflows/ci.yml).

## Types

mypy strict over `src`, `tests` and `tools`, CI job `mypy`. [`upstream-compat-check.yml`](../../.github/workflows/upstream-compat-check.yml)
runs mypy strict and an import check of every module against upstream main of
mcp-coder-utils, mcp-workspace and mcp-tools-py, on `repository_dispatch` or
`workflow_dispatch`, so interface breaks show before a release.

## Pylint

Errors and warnings; `C` and `R` are off except `R0401` (cyclic imports). It runs alongside
ruff because ruff does not fully cover pylint. CI job `pylint`, over `src`, `tests` and
`tools`, runs on every push with `--jobs 0`. It is not part of the local check gates: run
`run_pylint_check` only when CI reports a finding or when asked. See
[`pyproject.toml`](../../pyproject.toml) `[tool.pylint.messages_control]`.

## Architecture

import-linter ([`.importlinter`](../../.importlinter)), tach ([`tach.toml`](../../tach.toml))
and vulture run in CI, on the events in [CI events](#ci-events) (deptry too, see
[Dependencies](#dependencies)). Cycle checks: import-linter layer contracts and pylint
`R0401` run on push; tach runs on the PR. See
[`python.md`](python.md#architecture-enforcement). Why: [`enforcement.md`](../architecture/enforcement.md).

## File size

Small files suit an LLM's limited context window. CI job `file-size` runs
`mcp-coder check file-size --max-lines 750 --allowlist-file .large-files-allowlist`. The CLI
and the `check_file_size` MCP tool are the same implementation (mcp-workspace): both apply
`.large-files-allowlist`, and `.mcp.json` sets `--file-size-limit 750`. Update the allowlist with
`mcp-coder check file-size --update-allowlist --max-lines 750`. See [`repo.md`](repo.md#file-size-management). Why:
[`enforcement.md`](../architecture/enforcement.md).

## Dependencies

deptry (#1176, `[tool.deptry]`) checks that declared dependencies match the imports in `src`;
CI job `deptry` runs on PR and main push / dispatch (see [CI events](#ci-events)). Dependabot updates `pip` and `github-actions` dependencies. See
[`dependabot.yml`](../../.github/dependabot.yml). Why: [`enforcement.md`](../architecture/enforcement.md).

## Coverage

Reported, never a gate (#1178). The `coverage` job writes a diff-cover summary on PRs and
updates a gist badge on main. Local digest: `run_pytest_check(coverage=True)`. See
[`ci.yml`](../../.github/workflows/ci.yml).

## Security scanning

ruff `S` (with filters, #1170) and `PLE2502` (replaces bandit `B613`); bandit was dropped
(#1177). CodeQL runs as default setup (no workflow file). OpenSSF Scorecard
([`scorecard.yml`](../../.github/workflows/scorecard.yml)) runs weekly and on main and uploads
SARIF to code scanning.

Note: `mcp-coder verify` detects default setup through the API (needs Administration: Read).

## Tests

pytest jobs `unit-tests` and `integration-tests` in [`ci.yml`](../../.github/workflows/ci.yml),
split by markers (see [`pyproject.toml`](../../pyproject.toml) `[tool.pytest.ini_options]`),
run on every event.

- `unit-tests` excludes every registered `*integration` marker: the filter in
  `.claude/CLAUDE.md`, the same as `test@quick`.
- `integration-tests` selects the groups that need only local tools: `git_integration`,
  `install_integration`, `mlflow_integration`, `setup_integration`, `textual_integration`,
  `hub_ui_integration` (offscreen Qt), `toolkit_integration`, `crash_logging_integration`.
- External groups (`claude_cli_integration`, `copilot_cli_integration`,
  `langchain_integration`, `llm_integration`, `jenkins_integration`) run in the weekly Jenkins
  job (MarcusJellinghaus/AutoRunner#99). `hub_probe_integration` is manual: it reads real user
  data and needs `MCP_CODER_HUB_PROBE=1`.
- Every pytest step runs with `-rfEs`, so failures, errors and skip reasons show in the log.
  The JUnit XML is uploaded as `unit-tests-results` / `integration-tests-results`, also when
  tests fail.
- [`tests/test_ci_markers.py`](../../tests/test_ci_markers.py) fails when a registered
  `*integration` marker is selected by no `ci.yml` job and isn't on its allow-list, or isn't
  excluded by the `unit-tests` filter.
- `MCP_CODER_GROUP_SKIP_CHECK=1`: the run fails when a registered `*integration` marker named
  in `-m` (not after `not`) had no passed or failed test — all skipped, or none collected. Set
  on the `integration-tests` step; AutoRunner#99 sets it in its Windows stages. Off by
  default, so local runs where whole groups skip stay green.

## Repo hygiene

- `check-forbidden-folders` (PR-only): blocks `pr_info/`, `.scratch/` and non-empty profiler
  output.
- `check-sensitive-files` (PR-only, advisory, not required; shell step in `ci.yml`):
  warns with annotations and a job-summary table when a PR changes a file that is
  `read-only` under the **base** branch's `.mcp-file-access`, the rules file itself, or a
  watch-list path (`pyproject.toml`, `.claude/agents/`, `.claude/skills/`,
  `.github/workflows/`). Last matching rule wins; matching is case-insensitive; renames
  count for both paths. Known limits:
  - Rule patterns are matched as literal paths from the repo root (trailing `/` = folder).
    Wildcards, `**`, and patterns without a leading `/` that should match at any depth
    are not handled — fine while every rule is a plain rooted path.
  - An invalid base rules file is not detected (the MCP server treats it as all
    read-only).
  - A PR can suppress the check by editing `ci.yml` (`pull_request` runs the head's
    workflow; possible follow-up: `pull_request_target`). Advisory signal, not a security
    control.
  - Canonical spellings (`.mcp.json.`, `:stream`) are not matched.
  - Dependabot action bumps under `.github/workflows/` warn by design.
- `no-url-deps` ([`check_no_url_deps.py`](../../tools/check_no_url_deps.py)): no direct URL
  dependencies in `[project]` dependencies or extras; PyPI rejects them.
- `forbidden-calls` ([`check_forbidden_calls.py`](../../tools/check_forbidden_calls.py)):
  text scan of `src/` for literal `["git", …]` / `["gh", …]` argv lists and literal argv
  lists that run a Python quality tool (`["pytest", …]`, `"-m", "pytest"`,
  `"run", "pytest"`). Why: [`enforcement.md`](../architecture/enforcement.md#shim-boundary).

## Repo settings

`mcp-coder verify` reports the GITHUB SECURITY section (#1179, #1180), including the
Dependabot rows and the code-scanning alerts row; see
[`github.md`](github.md#repo-security-configuration-checks). `main` has no required status
checks and the `protect main` ruleset (#1294) is disabled (checked 2026-11-04), so nothing
on GitHub blocks a merge on a failing check.

**Job-name rule:** if required status checks are turned on, they must match CI job names.
Matrix entries report under their `name`. A renamed or removed job then blocks every PR
until the ruleset is updated.

## Badges

Transparency: anyone sees the check state at a glance (#1291). Setup stays in
[`github.md`](github.md#readme-badges).
