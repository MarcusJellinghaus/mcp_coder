# Python Setup

Python-specific configuration and tooling. Only relevant if your target repo is a Python project.

## `pyproject.toml`

> **Customize:** Use as a reference, not a direct copy. Adapt sections to your project's package name, dependencies, and tool configs.

**Principle:** Include architecture and quality tools in development dependencies.

**Reference:** See `pyproject.toml` in this repository for complete dependency setup including version constraints and optional dependency groups.

### Key Sections

The following `pyproject.toml` sections are read by the Python tools; `[tool.mcp-tools-py] formatter` also by mcp-coder's formatting:

| Section | Read by | Purpose |
|---|---|---|
| `[tool.mcp-tools-py] formatter` | mcp-tools-py (`run_format_code` MCP tool and mcp-coder's formatting) | Selects the formatter: `"black"` (isort + black) or `"ruff"` (ruff imports + ruff format). Optional while table detection is unambiguous |
| `[tool.mcp-tools-py] script-directories` | mcp-tools-py's checks and formatter, mcp-coder's toolkit (format and check); needs mcp-tools-py with #308 | Script folders (e.g. `tools`) that get the formatter, ruff, pylint and mypy, but not vulture, bandit, deptry, coverage or pytest |
| `[tool.ruff.format]` | `mcp__mcp-tools-py__run_format_code` | ruff format config; selects ruff when `formatter` is unset and `[tool.black]` is absent |
| `[tool.pytest.ini_options]` | `mcp__mcp-tools-py__run_pytest_check`, pytest CLI | Pytest config (markers, options) |
| `[tool.mypy]` | `mcp__mcp-tools-py__run_mypy_check`, mypy CLI | Mypy strict-mode config |
| `[tool.pylint.main]` / `[tool.pylint.messages_control]` | `mcp__mcp-tools-py__run_pylint_check`, pylint CLI | Pylint config |
| `[tool.ruff]` / `[tool.ruff.lint]` | `mcp__mcp-tools-py__run_ruff_check`, `mcp__mcp-tools-py__run_format_code` | Ruff lint + format config |

**`[tool.mcp-coder]` keys** (format switch, prompts, toolkit, setup, install): see [Project config](../configuration/project-config.md).

**Formatting requires a declared formatter.** mcp-coder formats through mcp-tools-py's resolution, the same one the `run_format_code` MCP tool uses: `[tool.mcp-tools-py] formatter`, else `[tool.ruff.format]` vs `[tool.black]`. A `pyproject.toml` that declares a formatter is required — with none, or with both tables and no `formatter` key, every formatting entry point fails before any LLM call. Set [`[tool.mcp-coder] format_code = false`](../configuration/project-config.md) to skip formatting instead. `mcp-coder verify` shows the toolkit's `formatter` item and its other tool items under the Toolkit row. The old `[tool.mcp-coder.implement] format_code` key is no longer read; `verify` flags it as `[ERR]`.

**Other sections:** `[tool.setuptools.packages.find] where` is read by the checks: it names the source folders ([Source Layout](#source-layout)). Other packaging sections (`[tool.setuptools_scm]`, etc.) are standard Python packaging configuration and not used by mcp-coder workflows.

### Prompt Configuration

`[tool.mcp-coder.prompts]`: see [Project config — Prompts](../configuration/project-config.md#prompts).

## Source Layout

The checks (mypy, pylint, pytest, vulture, …) look for code in `src/` and tests in `tests/`, or in the folders named by `[tool.setuptools.packages.find] where` and `[tool.pytest.ini_options] testpaths`. Recommended: `src/<package>/` plus `tests/`.

- **Code elsewhere** (e.g. `server.py` in the root): name its folders in `pyproject.toml`, move the code, or use mcp-coder [with checks off](README.md#adopting-an-existing-project).
- **Exception:** `where = ["."]` together with `tests/` breaks mypy ([mcp-tools-py#353](https://github.com/MarcusJellinghaus/mcp-tools-py/issues/353)).
- **Missing folders, today:**
  - neither the source nor the test folder exists → the checks fail with an error;
  - only one exists → code elsewhere is skipped and reported as ok ([mcp-tools-py#352](https://github.com/MarcusJellinghaus/mcp-tools-py/issues/352)).

## Dev Packages

pytest, pylint, mypy and deptry run in the project's `.venv`; the other tools come from mcp-tools-py's own environment ([mcp-tools-py toolkit](../configuration/toolkits.md#mcp-tools-py)). What the `.venv` needs:

| Package | Needed when |
|---|---|
| `mypy`, `pytest`, `pytest-json-report` | always — the default checks and tests |
| `pytest-xdist` | `[tool.pytest.ini_options] addopts` uses `-n` |
| `pylint`, `deptry` | `check@full`, or their own tools (`run_pylint_check`, `run_deptry_check`) |
| `pytest-cov` | coverage (`test@full`, `run_pytest_check` with `coverage`) |

Not needed in the `.venv`: ruff, black, isort, bandit, vulture, tach, lint-imports — they come from the tool environment.

## Using `mcp-coder.toml`

`pyproject.toml` can stay untouched: turn the checks off and declare the setup steps in a root `mcp-coder.toml`. Example: [Adopting an Existing Project](README.md#adopting-an-existing-project).

A standard layout alone is not enough:

- the checks need a declared formatter ([Key Sections](#key-sections)), unless `format_code = false`;
- the default `python` setup step installs the `dev` extra when the project defines one, else runs plain `uv sync`; a packaged project without `[project]` must declare its extras ([Built-in `python`](../configuration/setup.md#built-in-python)) — or declare `[tool.mcp-coder.setup]` steps.

Read only from `pyproject.toml`, never from `mcp-coder.toml`: the formatter choice, `[tool.setuptools.packages.find]`, `[tool.mcp-tools-py] script-directories` and `[tool.mcp-coder.install]`.

## `.python-version`

> **Customize:** Pin to your project's Python version.

Pins the Python version used for the repo. Tools like `pyenv` and `uv` read this file.

## Architecture Enforcement

> Overview: see [quality-and-security-checks.md](quality-and-security-checks.md).

Why the architecture is enforced, and which tool guards what: see
[enforcement.md](../architecture/enforcement.md).

### Import Architecture Enforcement

> **Customize (`.importlinter`):** Package names and contract definitions.

### Dependency Architecture Validation

> **Customize (`tach.toml`):** Module boundaries for your package.

### Dead Code Elimination

> **Customize (`vulture_whitelist.py`):** Project-specific false positives.

### Dependency Declaration Hygiene

> **Customize (`[tool.deptry]` in `pyproject.toml`):** The dev-only extras
> (`optional_dependencies_dev_groups`), per-rule ignores and the
> package-to-module name map.

## CI Workflow for Python

> Overview: see [quality-and-security-checks.md](quality-and-security-checks.md).

The general CI workflow structure is documented in [github.md](github.md#code-quality-ci). The matrix items are Python-specific:

| Check | MCP tool | CI command |
|---|---|---|
| `ruff-format` | `run_format_code` | `ruff format --check src tests tools` |
| `ruff` | `run_ruff_check` | `ruff check src tests tools` |
| `mypy` | `run_mypy_check` | `mypy --strict src tests tools` |
| `file-size` | `check_file_size` (mcp-workspace) | `mcp-coder check file-size --max-lines 750 --allowlist-file .large-files-allowlist` |
| `no-url-deps` | — | `python tools/check_no_url_deps.py` |
| `forbidden-calls` | — | `python tools/check_forbidden_calls.py` |
| `import-linter` | `run_lint_imports_check` | `lint-imports` |
| `vulture` | `run_vulture_check` | `vulture src tests vulture_whitelist.py --min-confidence 60` |
| `pylint` | `run_pylint_check` | `pylint --jobs 0 ./src ./tests ./tools` |
| `tach` | `run_tach_check` | `tach check` |
| `deptry` | `run_deptry_check` | `deptry src` |

Tests run as their own jobs (`unit-tests`, `integration-tests`); locally, use `run_pytest_check`.

## Development Tools

The shared `tools/` scripts and what to adjust per repo are listed in the [shared-files table](README.md#files-shared-with-other-projects).

### Formatting Tools

Format via `mcp__mcp-tools-py__run_format_code` (formatter chosen by `[tool.mcp-tools-py] formatter`); local formatting covers `tools/` too once mcp-tools-py with #308 is installed (`script-directories`); the CI formatter jobs are the backstop.

### Performance Analysis Tools

| Script | Purpose | Category |
|--------|---------|----------|
| `get_pytest_performance_stats.bat` | Collect test runtime statistics | Optional |
| `test_profiler.bat` | Profile slow tests | Optional |
| `test_profiler_generate_only.bat` | Generate profiler reports | Optional |
| `pydeps_graph.sh/bat` | Generate dependency visualization | Optional |
| `tach_docs.sh/bat/py` | Generate architecture documentation | Optional |

## Knowledge Base

`.claude/knowledge_base/python.md` provides Python-specific knowledge that the code review skills (`/implementation_review`, `/implementation_review_supervisor`) consult during reviews.
