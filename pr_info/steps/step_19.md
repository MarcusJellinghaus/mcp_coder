# Step 19 — Repos dialog as a table

## LLM prompt
Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_19.md`) only. Write the tests first, then the code. Run every check in the summary's "Checks" section, including the `hub_ui_integration` run, and fix failures. One commit.

Precondition: `GITHUB_LINK` is the only `RepoSetting` with `kind="link"` in `src/mcp_coder/hub/core/settings_ui.py`. If another one exists, write one line to `pr_info/.blocked.txt` and stop.

## WHERE
- `src/mcp_coder/hub/core/settings_ui.py`
- `src/mcp_coder/hub/ui/repo_dialog.py`
- Tests: `tests/hub/core/test_settings_ui.py`, `tests/hub/core/test_settings_ui_repo_extras.py`, `tests/hub/ui/test_repo_dialog.py`, `tests/hub/ui/test_repo_extras_ui.py`

## WHAT
- `RepoSetting.short_label: str | None = None`; `header_label(setting: RepoSetting) -> str` (short label, else label).
- Renumbered `order` and short labels:

| setting | order | header |
|---|---|---|
| `GITHUB_LINK` | 10 | Repo |
| `SHOW` | 20 | Show |
| `INTERACTIVE` | 30 | Interactive |
| `LAUNCH_BOT` | 40 | Bot |
| `CHORES` | 50 | Chores |
| `VERIFY` | 60 | Verify |
| `OPEN_REPO_SESSION` | 70 | Open session |
| `AUTO_MERGE` | 80 | auto_merge |
| `CHORE_LABEL` | 90 | Chore label |

- `_link` widget: repo name as link text (`<a href="{url}">{repo}</a>`), plain repo name without a URL.
- `RepoDialog`: a `QTableWidget` (rows = `payload.repos`, columns = settings with a factory, sorted by `order`); `widgets[(repo, setting.id)]` kept.

## HOW
- Header item per column: text `header_label(setting)`, tooltip `setting.label` (full name, e.g. "Launch interactive").
- Each cell: `setCellWidget(row, col, factory(...))`; disabled logic and the per-cell tooltip (`reason or setting.tooltip`) unchanged, including `--no-launch`.
- Vertical header hidden; `resizeColumnsToContents()`; dialog resized to fit the table; font = `zoomed_font(...)` from step 17.
- Chores button keeps "Chores (N)"; Verify and Open session keep their button text.
- Adding a setting stays one registry entry.

## ALGORITHM
```
settings = sorted(s for s in REPO_SETTINGS if s.kind in WIDGET_KINDS, key=order)
table = QTableWidget(len(repos), len(settings))
for c, s in enumerate(settings): header item(header_label(s), tooltip=s.label)
for r, repo in enumerate(repos): for c, s: widget = factory(...); tooltip; table.setCellWidget(r, c, widget); widgets[(repo, s.id)] = widget
```

## DATA
Column order: Repo | Show | Interactive | Bot | Chores | Verify | Open session | auto_merge | Chore label.

## Tests
- `sorted(REPO_SETTINGS, key=order)` ids in the table's order; orders unique.
- Dialog: header texts and tooltips; Repo cell shows the repo name as a link and opens the URL; no URL column; `--no-launch` disables Interactive / Bot / Open session cells with tooltips; disabled-reason tooltip per cell.

## Commit
`feat(hub): Repos dialog as a table`
