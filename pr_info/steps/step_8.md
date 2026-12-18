# Step 8 — Docs and Help → Legend example

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_8.md`.
> Update the docs and the legend text to match steps 1–7. Keep the change to
> what this step lists. One commit for the step.

## WHERE

- `src/mcp_coder/hub/ui/legend.py` — `LEVEL_EXAMPLES[Attention.RED]`
- `docs/hub/requirements.md` — R-41
- `docs/hub/data-model.md` — PR cell (§4.6 `flags` row), PR rows / PR-row
  attention, `PrHealth` payload (`requested_reviewers`, `ci_run_count`,
  `review_watermark` on PR rows), settings table (new key)
- `docs/hub/data-inventory/pr.md` — the "no watermark / comments never count
  without an issue" sentence; `pr.draft` row (blocked / unstable)
- `docs/hub/data-inventory/hub-memory-and-settings.md` — new `hub.json` row
- `docs/hub/data-inventory/row-view.md` — PR-row attention sentence (line ~50)
- Tests: the legend test under `tests/hub/ui/` if it asserts the example text

## WHAT / HOW

- **Legend**: add a red example such as
  `PR row without issue: conflict, CI failing, alerts, review feedback`.
- **R-41**: flags in severity order with counts in the cell text (`2 alerts`,
  `3 threads`, `1 comment`, `conflict`); `CI passed` / `approved` only when no
  other flag (except `merged`); `blocked` / `unstable` whatever the CI state,
  never on a draft; new `review requested`; tooltip lists every flag;
  filter values keep the flag names without counts.
- **data-model `flags` row**: the new order (label flags first), `PrFlag.label`,
  `shown_flags`, CI sources `N CI runs on the head: …`.
- **PR-row attention**: red for conflict, CI failing, final alerts, trusted
  feedback; dark red for untrusted; `behind base` no tint; issue rows unchanged.
- **Comments on PRs without an issue**: trusted comments counted when newer
  than the handled watermark, not by the PR author or `[bot]`; untrusted
  comments ignored, as before; threads and changes requested
  not filtered; right-click **Mark comments handled**; effect on the next
  `pr_health` run; Merge stays disabled while trusted feedback counts.
- **Settings row** (`data-model.md` table and `hub-memory-and-settings.md`):
  `prs.comments_handled` — `dict[str, str]`, `owner/repo#N` (casefolded) →
  UTC ISO (seconds); default `{}`; written by the Mark comments handled UI
  handler; read by `pr_health`; pruned after a full publish when the repo's
  fetched open-PR list lacks the PR.

## DATA

None (text only).

## Tests

Adjust the legend test only if it pins the RED example text.
