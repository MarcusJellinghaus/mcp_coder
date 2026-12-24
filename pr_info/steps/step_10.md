# Step 10 — CI example pinned by SHA

Issue point 11. See [summary.md](summary.md). Docs only.

## LLM prompt

> Read `pr_info/steps/summary.md` and this file (`pr_info/steps/step_10.md`). Implement
> step 10 only: pin both actions by SHA in the CI workflow example of `github.md`. Run the
> project's checks, then make one commit.

## WHERE

`docs/repository-setup/github.md` — "CI Workflow Example" YAML block only (around lines
640–705). Leave the two issue-workflow YAML blocks unchanged.

## WHAT

Replace each of the three occurrences:

- `actions/checkout@v4` → `actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1`
- `actions/setup-python@v4` → `actions/setup-python@6d4fd22b20465ccc0f7354476588e8df7c9ca0e0 # v7.1.0`

Values match `.github/workflows/ci.yml`.

## HOW / ALGORITHM / DATA

Docs only. None.

## TESTS

None new. `tests/cli/commands/test_define_labels_actions.py` reads `github.md` and must
still pass. Slow / integration tests: none.

## Commit

`docs(github): pin the CI example's actions by SHA`
