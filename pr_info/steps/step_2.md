# Step 2 — CI: pylint on every push, with `--jobs 0`

See [summary.md](./summary.md) (issue #1860, scope 1 and the CI-facing docs of scope 3).

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_2.md`). Implement
> step 2 only: move the `pylint` CI entry from `pr-checks` to `push-checks` with
> `--jobs 0`, reword the affected `ci.yml` comments, and update the CI-facing docs listed
> below. No Python code changes. Run the project's required checks. One commit.

## Test-first note

No tests: no test pins the CI job layout (issue constraint). The change is verified after
merge by a feature-branch CI run (see summary, "After merge").

## WHERE / WHAT / HOW

### 1. `.github/workflows/ci.yml`

- **Move** the `pylint` matrix entry and its Qt comment line from `pr-checks` to the end of
  `push-checks`'s `matrix.check` list. Keep `name: "pylint"` and
  `install: ".[dev,langchain,hub]"`. New command:

  ```yaml
  # Qt system libs: astroid imports the allow-listed PySide6 C extensions; script shared with integration-tests
  - {name: "pylint", install: ".[dev,langchain,hub]", cmd: "bash tools/ci_install_qt_libs.sh && pylint --version && pylint --jobs 0 ./src ./tests ./tools"}  # configuration via pyproject.toml; --jobs 0: runners aren't shared
  ```

- `pr-checks` keeps `tach` and `deptry`.
- **Comments** — make them true now that a slow check runs on push:
  - Header line `#   Feature push  → first-line checks + tests: fast, catch most errors early.`
    → `#   Feature push  → first-line checks + tests: catch most errors early.`
  - Header line `#   Pull request  → backup checks + tests: slow, or redundant with earlier gates.`
    → `#   Pull request  → backup checks + tests: rarely triggered, or redundant with earlier gates.`
  - `# First-line checks: run on every push, not again on the PR.` and
    `# Backup checks: run on PR, main push and dispatch.` stay.
- Do not touch the integration-tests comment "script shared with the pylint entry" — still true.

### 2. `docs/repository-setup/quality-and-security-checks.md`

- "CI events" intro: `First-line checks run on feature-branch push: fast, they catch most
  errors early. Backup checks run on the PR: slow, or redundant with earlier gates.` →
  `First-line checks run on feature-branch push: they catch most errors early. Backup checks
  run on the PR: rarely triggered, or redundant with earlier gates.`
- First-line row (ruff-format, …): gate wording `mypy per task; mypy, pylint and fast pytest
  at the end, as a gate` → `mypy and ruff per task; mypy, ruff and fast pytest at the end, as a gate`.
- pylint row → `| pylint | ✅ | — | ✅ | First-line: no local gate runs it (#1860); ruff is the main linter (#1163) |`.
- "Lint": `` `PLW1510`, `PLE2502`, `PLC0415` `` → `` `PLE` and `PLW` (not `PL` as a whole: it
  would enable `PLR`; pylint `W0603` is owned by ruff `PLW0603`), `PLC0415` ``.
- "Pylint": add that it runs on every push with `--jobs 0` and is not part of the local
  check gates; run `run_pylint_check` only when CI reports a finding or when asked.
- "Architecture": `Cycle checks: import-linter layer contracts run on push; pylint `R0401`
  and tach run on the PR.` → `Cycle checks: import-linter layer contracts and pylint `R0401`
  run on push; tach runs on the PR.`

### 3. `docs/repository-setup/python.md`

Command table row: `pylint ./src ./tests ./tools` → `pylint --jobs 0 ./src ./tests ./tools`.

### 4. `docs/architecture/enforcement.md`

Cycle paragraph: `finds any cyclic import between modules and also runs locally` →
`finds any cyclic import between modules and runs in CI on every push`.

## ALGORITHM / DATA

None (config and prose only).

## Done when

- `pylint` is in `push-checks` with `--jobs 0`, absent from `pr-checks`; job name unchanged.
- No `ci.yml` comment or listed doc claims push checks are all fast or that pylint runs only on the PR.
- The project's required checks pass.
