# review-plan review log 1

## Round 1 — 2026-12-25

**Findings**:

pr_info/steps/step_2.md:61 — medium — The planned `--extras` help text says that on `--source local --use-sync` the default is `dev` only when the project defines it, else plain `uv sync`. That is wrong for three cases where `dev` is still requested: dynamic `optional-dependencies`, a uv workspace root, and a packaged project without `[project]` (which keeps failing). The help text should match the summary table and the step 4 wording for `docs/cli-reference.md`.
pr_info/steps/step_1.md:70 — low — Two DATA rows use `…` for one value: dynamic `optional-dependencies` gives `("dev", …)` and the `[tool.uv] package = false` row gives `(…, "skip")`. TESTS asks for one test per row, so these rows have no defined expected result. Fill them in, e.g. `("dev", "try")` for dynamic extras without `[build-system]`.

**Decisions**:

tasks

- In pr_info/steps/step_2.md (around line 61), rewrite the planned `--extras` help text for `--source local --use-sync` so it matches the summary table and the step 4 wording for `docs/cli-reference.md`. It must say that `dev` is still requested for dynamic `optional-dependencies`, for a uv workspace root, and for a packaged project without `[project]`, and that plain `uv sync` is used only when the project is known not to define `dev`.
- In pr_info/steps/step_1.md (around line 70), replace the `…` placeholders in the DATA table with concrete values. Dynamic `optional-dependencies` should get its full expected tuple, e.g. `("dev", "try")` when there is no `[build-system]`, with separate rows for other build-system cases if they differ. The `[tool.uv] package = false` row needs an explicit first value. Every row then has a defined expected result for its test.

**Changes**:

applied
applied
applied
