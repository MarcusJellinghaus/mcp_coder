# Step 2: Help text and docs name `Epic`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md` exactly.
> Text-only changes; no logic, no new tests. Say `Epic`; describe `Overview` as still accepted (removed in Phase 2).
> Run `run_format_code`, pylint, mypy and the fast pytest set (`-n auto`, CLAUDE.md markers); all must pass. One commit.

## Precondition

Step 1 is done: `labels.json` `ignore_labels` is `[Overview, Epic, blocked, wait]` with `"epic": true` on `Overview` and `Epic`. If not, write one line to `pr_info/.blocked.txt` and stop.

## WHERE / WHAT

| File | Change |
|------|--------|
| `src/mcp_coder/cli/gh_parsers.py` (define-labels epilog) | `Create missing ignore labels (Overview, blocked, wait)` → `(Overview, Epic, blocked, wait)`; keep line width ≤ the existing lines (rewrap if needed). |
| `src/mcp_coder/config/labels_schema.md` | Top-level example: `"ignore_labels": [{"name": ..., "color": ..., "description": ..., "epic": ...}, ...]`. "Ignore-label Fields" table: new row `` `epic` \| bool \| no \| Marks an epic label (`Epic`, `Overview`). Does not change the hold. `` |
| `docs/getting-started/label-setup.md` ("Ignore labels" table) | Add row `` `Epic` \| Parent of sub-issues; cannot be implemented by itself ``, after `Overview`. `Overview` row: append "(still accepted; use `Epic` for new epics)". |
| `docs/cli-reference.md` (`gh-tool define-labels`, ~line 626) | `(`Overview`, `blocked`, `wait`)` → `(`Epic`, `Overview` (still accepted; use `Epic` for new epics), `blocked`, `wait`)`. |
| `docs/repository-setup/github.md` (~line 204) | Ignore-label list → `` (`Epic`, `Overview` (still accepted; use `Epic` for new epics), `blocked`, `wait`) ``. |
| `tools/jenkins_status_check.md` line ~19 | `(`blocked`, `wait`, `Overview`; …)` → `(`blocked`, `wait`, `Epic`, `Overview` (still accepted); …)`. |
| `tools/jenkins_status_check.md` line ~37 | `status-01`, Overview and human-action labels → `status-01`, `Epic` / `Overview` (still accepted) and human-action labels. |
| `.claude/skills/epic_run/SKILL.md` ("Series and dependencies", ~line 35) | "The epic carries the ignore label" → "The epic carries the ignore label `Epic` (or `Overview`)". |

## HOW

Edit text in place with `edit_file`; no structural changes. Do not touch `docs/hub/**` (design snapshots).

## ALGORITHM / DATA

None (documentation only).

## Verification

- `search_files` for `Overview, blocked, wait` and `` `Overview`, `blocked`, `wait` `` in `src/`, `docs/` (excluding `docs/hub/`), `tools/`, `.claude/` returns no hits.
- Checks pass (the epilog is a string literal; no test asserts its text — if one does, update it).
