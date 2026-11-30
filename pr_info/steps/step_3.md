# Step 3 — Docs and argparse description

One commit. Requires Step 2. No tests (text only); existing doc tests must pass.

## Precondition

If `format_validation_summary` in `src/mcp_coder/cli/commands/define_labels.py`
does not print an `Ignore labels:` line, write one line to `pr_info/.blocked.txt`
and stop.

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_3.md`. Implement Step 3
> only: update the docs and the argparse description listed below. Keep the text
> short and factual. Do not change `command_catalog.py` or the command table in
> `docs/cli-reference.md`. Run pylint and the fast pytest suite (`-n auto`, integration
> markers excluded, includes `tests/docs/`), run the formatter, and make exactly
> one commit.

## WHERE / WHAT

- `src/mcp_coder/cli/gh_parsers.py` (line ~40): description →
  `"Sync workflow and ignore label definitions to a GitHub repository."`
- `src/mcp_coder/config/labels_schema.md`:
  - Top-level structure: `"ignore_labels": [{"name": ..., "color": ..., "description": ...}, ...]`.
  - New "Ignore-label fields" table: `name` (GitHub label name, unique ignoring
    case, ≤ 50 chars), `color` (hex without `#`), `description` (≤ 100 chars), all
    required. Issues carrying one are skipped by mcp-coder; names match ignoring
    case.
- `docs/getting-started/label-setup.md`:
  - New `## Ignore labels` section after "Label Configuration": table of
    `Overview` / `blocked` / `wait` with what each means (descriptions from
    `labels.json`); issues with any of them (any case) are not processed by the
    coordinator, PR-health checks, issue-stats or vscodeclaude; `define-labels`
    creates missing ones, never updates or deletes existing ones, and logs a
    difference (color, description, or name case) at INFO.
  - "Output" section: mention the summary lines `Labels synced: ...` and
    `Ignore labels: Created=N, Unchanged=N, Differs=N`.
- `docs/cli-reference.md` (`### gh-tool define-labels`, line ~619): say it also
  creates missing ignore labels (`Overview`, `blocked`, `wait`) without
  overwriting existing ones; document the `Ignore labels:` summary line directly
  after `Labels synced:`.
- `docs/repository-setup/github.md` (lines ~194–200): comment on step 2 →
  "Create/update status labels, create missing ignore labels"; step 3 →
  "Confirm status labels and the ignore labels (`Overview`, `blocked`, `wait`)
  exist".

## DATA

None.

## Done when

pylint and the fast pytest suite pass (including
`tests/docs/test_cli_reference.py`).
