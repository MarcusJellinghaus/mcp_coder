# Summary — #1812 feat(hub): rename favourites — label "pinned" (📌) and local "starred" (★); group switch to View

## Goal

"Favourite" names two mechanisms. This change renames them and turns the
Favourites toolbar button into a plain group switch in the View menu:

- **Label favourites → Pinned.** GitHub label `pinned` (was `favourite`), flag
  `"pinned": true` in `labels.json`, 📌 before the title.
- **Local favourites → Starred.** Right-click **Star** / **Unstar**, View →
  **Star an issue…** (Ctrl+Shift+F), ★ before the title. Stored as before
  in `hub.json` `favourites.local`.
- **Group:** "Pinned & starred". Switched by View → **Pinned & starred group**
  (checkable, default on), setting key `filters.show_favourites` unchanged.
- **Switch off = no group, nothing else.** Pinned / starred rows stay in their
  work group or the PR group and go through the Show buttons like any row.

## Architectural / design changes

1. **Flag rename in the label config** (`config/labels.json`,
   `config/label_config.py`). The `hub_labels` bool flag is now `pinned`.
   `get_favourite_label_names` keeps its name and reads `"pinned"`.
   `labels.json` is bundled only: no migration.
2. **Selector values are user-visible names.** `FAVOURITES = "pinned"`,
   `LOCAL_FAVOURITES = "starred"` (`hub/core/rows/favourites.py`). They show
   in the Next Action tooltip "listed because: …". Constant names stay.
3. **Title cell** (`hub/core/columns/basic.py`): new `PINNED_MARKER = "📌 "`
   before the existing `★ ` marker, so a row both pinned and starred shows
   `📌 ★ title`. Sort key is unchanged (casefolded title).
4. **Star is offered whenever the row is not starred** (`_applies_add` uses
   `not is_local_favourite`), pinned rows included.
5. **Group switch semantics** (`hub/core/filters.py`): the
   `<= FAVOURITE_SELECTORS` branch in `_passes` is removed. Off now only
   skips `lift_favourites` (already the case in `hub/core/publish.py`). On is
   unchanged: pinned / starred rows pass every Show button and are lifted
   into the group.
6. **Toolbar → View menu** (`hub/core/ui_registry.py`,
   `hub/ui/window_chrome.py`, `hub/ui/main_window.py`). `show_favourites`
   leaves `TOOLBAR_TOGGLES`. `window_chrome.py` defines a UI-only
   `PINNED_GROUP_TOGGLE = ToolbarToggle(..., key="filters.show_favourites")`
   outside `TOOLBAR_TOGGLES` and a checkable `QAction` in View, initialised by
   `_toggle_checked` and written through `ui_registry.apply_toggle` (→
   `engine.set_filters`). `MenuEntry` cannot be checkable, hence UI-only,
   like `_build_prs_menu`.

No new modules, no new settings keys, no `hub.json` migration.

## Decisions taken in planning

| Topic | Decision |
|---|---|
| Group switch on | Unchanged: pinned / starred rows pass every Show button and form the group. |
| Internal identifiers | Kept: `FAVOURITES`, `LOCAL_FAVOURITES`, `FAVOURITE_SELECTORS`, `is_favourite`, `lift_favourites`, `FAVOURITES_KEY`, `FAVOURITES_LABEL`, `get_favourite_label_names`, `LabelCatalogue.favourite_labels`, action ids `add_favourite` / `remove_favourite` / `add_favourite_dialog`, module names. |
| `HIDDEN_MESSAGE` | `"starred — hidden by a Show button or a column filter"` |
| Dialog title | `"Star an issue"` |
| Qt menu text | `"Pinned && starred group"` (single `&` is a mnemonic). |
| Docs | One final step updates all docs. |

## Files modified

```
src/mcp_coder/config/
    labels.json                         # step 1
    label_config.py                     # step 1
    labels_schema.md                    # step 1
src/mcp_coder/hub/core/
    labels.py                           # step 1 (comment only)
    rows/favourites.py                  # step 2
    columns/basic.py                    # step 2
    groups.py                           # step 2
    actions/favourites.py               # step 2
    ui_registry.py                      # steps 2, 4
    filters.py                          # step 3
    publish.py                          # step 4 (module docstring)
src/mcp_coder/hub/ui/
    favourite_dialog.py                 # steps 2, 3
    window_chrome.py                    # step 4
    main_window.py                      # step 4
    favourites.py                       # step 4 (docstring)
tests/config/test_hub_labels.py                         # step 1
tests/cli/commands/test_define_labels_execute.py        # step 1
tests/hub/core/test_labels.py                           # step 1
tests/hub/core/test_publish.py                          # steps 1, 2
tests/hub/core/test_publish_column_filters.py           # step 1
tests/hub/core/test_publish_favourites.py               # steps 1, 3
tests/hub/core/test_publish_pr_rows.py                  # step 3
tests/hub/core/rows/test_favourites.py                  # step 2
tests/hub/core/columns/test_basic.py                    # step 2
tests/hub/core/actions/test_favourites.py               # step 2
tests/hub/core/actions/test_refresh_issue.py            # step 2
tests/hub/core/test_groups.py                           # step 2
tests/hub/core/test_filters.py                          # steps 2, 3
tests/hub/core/test_column_filters.py                   # step 2
tests/hub/core/sources/test_pr_health_open_prs.py      # step 2
tests/hub/core/test_ui_registry.py                      # steps 2, 4
tests/hub/ui/test_window_chrome.py                      # steps 2, 4
tests/hub/ui/test_favourite_dialog.py                   # step 2
docs/cli-reference.md                                   # step 5
docs/getting-started/label-setup.md                     # step 5
docs/hub/requirements.md                                # step 5
docs/hub/architecture.md                                # step 5
docs/hub/open-decisions.md                              # step 5
docs/hub/data-model.md                                  # step 5
docs/hub/data-inventory/{hub-memory-and-settings,status-label,work-groups,row-view,pr,holds,issue}.md  # step 5
```

No files are created or deleted.

## Steps

1. Label config: `favourite` → `pinned` (name, description, flag).
2. Hub naming: selector values, 📌 / ★ markers, tooltips, group label, Star / Unstar / Star an issue…
3. Group switch off only removes the group (`_passes` branch removed).
4. Group switch moves from the toolbar to View → Pinned & starred group.
5. Docs.

## After the merge (manual, not part of this PR)

Per configured repo, before anyone runs `define-labels` with the new `labels.json`:

```
gh label edit favourite --name pinned --description "Listed in the hub even when not active; shown in the Pinned & starred group when it is on"
```
