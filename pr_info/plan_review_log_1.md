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

## Round 2 — 2026-12-25

**Findings**:

pr_info/steps/step_4.md:13 — medium — The planned `--extras` wording for `docs/cli-reference.md` says `dev` is requested "only when the project defines it … or is a uv workspace root, else plain `uv sync`". That leaves out the packaged project without a `[project]` table, which still requests `dev` and keeps failing (summary table, `dev_fails`). The wording now contradicts the summary and the `--extras` help text fixed in round 1 (`step_2.md:61-65`). Align it with that help text, and do the same for the `project-config.md` exception at line 16-17, which points back to this wording.
pr_info/steps/step_4.md:11 — medium — `docs/cli-reference.md` is 749 lines and the file-size limit is 750. Step 4 adds wording to both `--extras` and `--use-sync` there, so any net new line fails the size check, and step 4's "commit when checks pass" cannot be met as planned. State that the cli-reference edits must replace text without adding lines (e.g. one sentence plus a link to `docs/configuration/setup.md#built-in-python`), or plan an allowlist entry or a split.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (around line 13), rewrite the planned `--extras` wording for `docs/cli-reference.md` so it matches the `--extras` help text in step_2.md:61-65 and the summary table. `dev` is still requested for dynamic `optional-dependencies`, for a uv workspace root, and for a packaged project without `[project]` (which keeps failing, `dev_fails`). Plain `uv sync` is used only when the project is known not to define `dev`. Make the same correction to the `project-config.md` exception at step_4.md:16-17, which points back to this wording.
- In pr_info/steps/step_4.md (around line 11), state that `docs/cli-reference.md` is at 749 of 750 lines, so the `--extras` and `--use-sync` edits there must replace existing text without adding net lines. Keep each to one sentence plus a link to `docs/configuration/setup.md#built-in-python` for the detail. Add a check that the file stays at or under the limit before committing.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-25

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
