# Step 5 — Dev packages for the project `.venv`

Issue point 9. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_5.md`). Implement
> step 5 only: list in `python.md` which dev packages the project's `.venv` needs. Run the
> project's checks, then make one commit.

## WHERE

`docs/repository-setup/python.md` — new section `## Dev Packages`, after "Source Layout".

## WHAT

What the project's `.venv` needs:

- Default checks: `mypy`, `pytest`, `pytest-json-report`
- `pytest-xdist`: only if `addopts` uses `-n`
- `pylint`, `deptry`: only for `check@full` or their own tools
- `pytest-cov`: only for coverage
- Not needed, they come from the tool environment: ruff, black, isort, bandit, vulture,
  tach, lint-imports

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None. Slow / integration tests: none.

## Commit

`docs(repository-setup): list the dev packages the project venv needs`
