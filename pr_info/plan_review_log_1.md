# review-plan review log 1

## Round 1 — 2026-12-07

**Findings**:

pr_info/steps/step_2.md:11 — medium — The rename list misses three places that still use the old ignore-only text. `tests/cli/commands/test_define_labels_ignore.py:123` matches `"Failed to create ignore label 'wait'"`, so this step's tests will fail. `docs/cli-reference.md:658` and `docs/getting-started/label-setup.md:117` print the old `Ignore labels: Created=…` summary line. `docs/getting-started/label-setup.md:57` describes create-only sync as covering ignore labels only. Add all four to WHERE/Tests so the step's commit stays green and the docs match the new output.
pr_info/steps/summary.md:65 — low — Dropping the "quitting" flag goes against the issue's Decisions row ("Tray Quit and Ctrl+C set a 'quitting' flag the close hook honours"). The plan bases this on a probe of `app.quit()` hiding the window and then quitting. Record this departure in the issue or PR so the reviewer doesn't read it as a missed requirement. Step 11's visible-window Quit and Ctrl+C tests must stay mandatory.
pr_info/steps/step_4.md:65 — low — `build_snapshot` calls `load_label_catalogue()` on the bundled `labels.json` and does not take a catalogue as input. "A catalogue with `favourite_labels`" therefore cannot be passed in. The test should rely on the bundled `favourite` entry added in step 1, or say what to monkeypatch.
pr_info/steps/step_6.md:12 — low — The test file `tests/hub/ui/test_favourites_group.py` does not follow the module name `src/mcp_coder/hub/ui/favourites.py`. The knowledge base says tests mirror source, so name it `tests/hub/ui/test_favourites.py`.

**Decisions**:

tasks

- In pr_info/steps/step_2.md, add these to WHERE/Tests: update the assertion in tests/cli/commands/test_define_labels_ignore.py:123 that matches "Failed to create ignore label 'wait'" to the new message text; update the 'Ignore labels: Created=…' summary line in docs/cli-reference.md:658 and docs/getting-started/label-setup.md:117 to the new output; update docs/getting-started/label-setup.md:57 so create-only sync no longer covers ignore labels only.
- In pr_info/steps/step_4.md:65, change the build_snapshot test so it does not pass a catalogue with favourite_labels, because build_snapshot loads the bundled labels.json through load_label_catalogue(). Base the test on the bundled 'favourite' entry added in step 1, or name the exact function to monkeypatch (load_label_catalogue).
- In pr_info/steps/step_6.md:12, rename the planned test file from tests/hub/ui/test_favourites_group.py to tests/hub/ui/test_favourites.py so it mirrors src/mcp_coder/hub/ui/favourites.py, and update every other reference to that test file in the plan.

**Changes**:

applied
applied
applied
applied
