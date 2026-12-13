# review-plan review log 1

## Round 1 — 2026-12-13

**Findings**:

pr_info/steps/step_3.md:75 — medium — The anchor loop skips any anchor whose group has fewer than 2 nodes, not only anchors that are closed (missing from `components`). Decision 13 says an anchor that is still open but whose group has fewer than two ranked members should end with the "group no longer open" note. Under this plan the chart instead jumps to whatever other former member still has a chartable group, which can be a different group after a split. Only skip anchors missing from `components`; the first anchor found decides, and fewer than 2 nodes there returns `None`. Change the test at step_3.md:110 to match.
pr_info/steps/step_6.md:75 — medium — `on_snapshot` inherits the same fallback, so refresh does not do what Decision 13 says when the anchor stays open but its group stops being chartable. The refresh test at step_6.md:111-113 needs a case for an open anchor whose group drops below 2 nodes, expecting `closed`.
pr_info/steps/step_6.md:1 — medium — Step 6 is too big for one commit with TDD: canvas painting, metrics, colours, legend HTML, zoom, double-click, dialog registry, handler, refresh, `UiExtension` and registration, plus 8 test groups. Split it in two. 6a: `ChartCanvas`, `ChartDialog`, `notes_html`, colours, zoom and double-click. 6b: `open_dependency_chart`, `DIALOGS` reuse, `on_snapshot` refresh, `install` and the `extensions/__init__.py` registration.
pr_info/steps/step_3.md:87 — low — Outside-blocker and count-only lines are built only for nodes, from `graph.extra` and the nodes' `open_blockers`. A parent member blocked from outside the group, or by a count-only blocker, gets no line, although Decision 9 shows all open members and Changes 2 lists outside blockers "per issue". Either cover parents too, or say in the plan that they are left out on purpose.
pr_info/steps/step_6.md:83 — low — `install` stores the label catalogue in a module-level global, so `_on_snapshot` (which the tests at step_6.md:111 call directly) depends on `install` having run first and needs a `global` statement. Bind the catalogue with a closure or `partial` when connecting `snapshot_ready` instead.
pr_info/steps/step_2.md:56 — low — The ALGORITHM sorts roots and unvisited members with a plain `sorted(...)`, i.e. by key. HOW (step_2.md:45-47) sorts them by `(rank, key)`, the same as siblings. This contradiction decides the top-level row order, so make the ALGORITHM line use `(rank, key)`.

**Decisions**:

tasks

- pr_info/steps/step_3.md:75 — Change the anchor loop so it skips only anchors missing from `components` (closed). The first open anchor found decides the result. If that anchor's group has fewer than 2 nodes, return `None`, which shows the 'group no longer open' note from Decision 13. Do not fall through to another former member's group. Update the test at step_3.md:110 to expect `None` for an open anchor whose group has fewer than 2 nodes.
- pr_info/steps/step_6.md:75 — Make `on_snapshot` refresh follow the corrected anchor rule from step 3: an anchor that is still open but whose group drops below 2 nodes ends in the `closed` state. Add a refresh test case for this scenario next to the tests at step_6.md:111-113.
- pr_info/steps/step_6.md — Split step 6 into two steps, each with its own tests. Step 6a covers `ChartCanvas`, `ChartDialog`, `notes_html`, colours, zoom and double-click. Step 6b covers `open_dependency_chart`, `DIALOGS` reuse, `on_snapshot` refresh, `install` and the `extensions/__init__.py` registration. Renumber later steps and update any cross-references in the plan.
- pr_info/steps/step_3.md:87 — Build the outside-blocker and count-only blocker lines for every open member shown in the chart, including parent members, not only for nodes. Decision 9 and Changes 2 ask for them per issue. Add a test for a parent member that has an outside blocker.
- pr_info/steps/step_6.md:83 — Stop storing the label catalogue in a module-level global in `install`. Bind it with a closure or `functools.partial` when connecting `snapshot_ready`, so `_on_snapshot` takes the catalogue explicitly and the tests at step_6.md:111 can call it directly without `install` having run.
- pr_info/steps/step_2.md:56 — Make the ALGORITHM sort roots and unvisited members by `(rank, key)`, matching HOW at step_2.md:45-47 and the sibling order.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-13

**Findings**:

pr_info/steps/step_5.md:66 — low — Edges with an end that has no bar are skipped and are not listed anywhere. The case: a parent whose span is empty (an open epic whose children are all closed or are parents). Its blocker links then vanish from the chart, against the acceptance line "every blocker → blocked link inside the group is drawn". Fix: list these edges as text in `notes_html` (e.g. `#a blocks #b`), and add a test to step 3 or step 5.
pr_info/steps/step_3.md:85 — low — Cycle detection looks only at solid edges. A blocking loop through a parent (e.g. parent P blocks node N and N blocks P) is two dashed edges, so it is drawn as a loop and not listed. The acceptance says "a cycle is marked, not drawn as a loop". Fix: either run the same reachability test over all in-group edges, or state in the plan that dashed loops are drawn on purpose.
pr_info/steps/step_7.md:44 — low — The reuse branch says "set the new payload, `closed = False`" in that order. If `set_payload` rebuilds the notes from `self.closed`, a reused closed dialog keeps the "group no longer open — not updating" note. Fix: set `closed = False` before `set_payload`, and test that the note is gone after reusing a closed dialog.
pr_info/steps/step_6.md:46 — low — The three-way colour class from Decision 11 (critical / slack / neutral) is decided only inside `paintEvent`. No test checks it (the canvas test only asserts `grab()` is not null), so the acceptance item "critical path is highlighted" has no automated check. Fix: put a pure `colour_role(item) -> str` next to `layout_chart` in `chart_layout.py` and parametrize-test it in step 5.

**Decisions**:

tasks

- pr_info/steps/step_5.md:66 — Stop dropping edges that have an end without a bar. List each one as text in `notes_html` (e.g. `#a blocks #b`), so every blocker → blocked link inside the group still appears. Add a test with a parent whose span is empty (an open epic whose children are all closed or are parents) and assert its blocker links show up in the notes.
- pr_info/steps/step_3.md:85 — Run cycle detection over all in-group edges, solid and dashed, so a loop through a parent is marked instead of drawn. Add a test where parent P blocks node N and N blocks P, and assert the cycle is detected and listed.
- pr_info/steps/step_7.md:44 — In the dialog reuse branch, set `closed = False` before calling `set_payload`. Add a test that reuses a closed dialog and asserts the 'group no longer open — not updating' note is gone.
- pr_info/steps/step_6.md:46 — Move the critical / slack / neutral colour choice (Decision 11) out of `paintEvent` into a pure `colour_role(item) -> str` function in `chart_layout.py`, next to `layout_chart`. Have `paintEvent` call it, and add a parametrized test for it in step 5.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-13

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
