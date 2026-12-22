# review-plan review log 1

## Round 1 — 2026-12-22

**Findings**:

pr_info/steps/step_2.md:10 — medium — Step 2 moves the model to `config/` and also changes its logic in the same commit: strict validation, `functools.cache`, `MappingProxyType`, `category` required, `default_status: str`, lenient handling deleted. Together that touches about 20 src files and about 40 test files. This goes against "Move, don't change" in the refactoring principles, and the move can't be checked on its own. Split it into a pure move (step 2a, with `move_symbol`) and a separate strict/cached step (2b).
pr_info/steps/step_2.md:81 — medium — `_validate_shape` has no type check for `promotes_to` / `promotes_to_when_blocked`, and step 4, which adds these fields, adds none either. A non-hashable value such as a list reaches `_validate_promotions` (`target not in names`) and raises `TypeError` instead of `ValueError`. That breaks decision 7: one rule, field types checked. Require both fields to be str when present.
pr_info/steps/step_2.md:114 — low — The TESTS item only covers dicts that the builder now rejects. Direct constructions such as `LabelCatalogue(statuses={}, default_status=None)` in `tests/hub/core/test_links.py:36` also break: `default_status` becomes `str`, so mypy fails. They are not listed.
pr_info/steps/step_3.md:33 — medium — "`_filter_eligible_vscodeclaude_issues` take the catalogue" leaves callers out of WHERE: `workflows/vscodeclaude/eligible_launch.py:129` and `issues.py:268,386`. It also conflicts with the accepted reaction in step 7 (step_7.md:72): the `ValueError` is only "handled as a cache error" if the catalogue is loaded inside the `try` of `get_cached_eligible_vscodeclaude_issues`. Fix: keep that function's signature, have it call `load_label_catalogue()` itself, and pass the catalogue only to `_is_issue_eligible`.
pr_info/steps/step_3.md:99 — medium — The TESTS list misses `tests/hub/test_awaiting_blocker_loop.py`. It calls `_filter_eligible_vscodeclaude_issues([issue], "me")` and reads raw config with `load_labels_config(get_labels_config_path())`. It also misses `tests/workflows/vscodeclaude/test_closed_issues_integration.py`, which calls the same function. Both break when its signature changes.
pr_info/steps/step_4.md:19 — low — The step names `approval._targets`, but the function is called `approval_targets` (`workflows/analyse_issue/approval.py:124`). Also at line 49.
pr_info/steps/step_6.md:80 — medium — The TESTS item misses `tests/hub/test_awaiting_blocker_loop.py:118,128`. It passes a raw `labels_config` dict to `issues_to_park`, whose signature this step changes to take a `LabelCatalogue`. Step 7 lists the file only for the vscodeclaude helpers.
pr_info/steps/step_7.md:102 — medium — The TESTS item misses direct `StatusInfo(...)` constructions with `session_eligible=`, e.g. `tests/hub/core/actions/test_assign.py:38`. They break once `session_eligible` becomes a property derived from `vscodeclaude`.
pr_info/steps/step_9.md:85 — medium — The TESTS item misses `tests/hub/core/rows/test_favourites.py:52`. It uses `dataclasses.replace(make_catalogue(), favourite_labels=...)`, which fails once `favourite_labels` becomes a property derived from `hub_labels`. The test has to build its data through `hub_labels`.
pr_info/steps/step_9.md:85 — low — Step 9 deletes `get_promotions`, but its TESTS item doesn't update the step 5 test in `tests/config/test_label_catalogue.py` that compares `promotions()` with `get_promotions` (step_5.md:79).
pr_info/steps/step_12.md:51 — medium — The guard rules don't flag production code in `src/` (outside `config/`) that calls `catalogue_from_config(...)`. A module could then parse and hand around raw dicts again, against decisions 3 and 5 ("Callers get it from one function and pass no paths or raw dicts around"). Add a rule: `catalogue_from_config` is allowed in `tests/` only, not in `src/` or `tools/` outside `config/`.

**Decisions**:

tasks

- pr_info/steps/step_2.md: split step 2 into two steps. Step 2a is a pure move of the label model into `config/` with `move_symbol`, with no logic change. Step 2b is a separate step for the logic changes: strict validation, `functools.cache`, `MappingProxyType`, required `category`, `default_status: str`, and removing lenient handling. Renumber or cross-reference the later steps to match, and update the summary or overview if it lists steps.
- pr_info/steps/step_2.md (`_validate_shape`, ~line 81) and pr_info/steps/step_4.md: require `promotes_to` and `promotes_to_when_blocked` to be `str` when present, and raise `ValueError` otherwise. A non-hashable value such as a list must not reach `_validate_promotions`. Add a test case for a list-valued `promotes_to` that expects `ValueError`.
- pr_info/steps/step_2.md TESTS item (~line 114): also list direct `LabelCatalogue(...)` constructions that pass `default_status=None` or an empty `statuses`, e.g. `tests/hub/core/test_links.py:36`. They must be updated because `default_status` becomes `str`.
- pr_info/steps/step_3.md (~line 33): keep the signature of `get_cached_eligible_vscodeclaude_issues`. Have it call `load_label_catalogue()` inside its existing `try`, so the `ValueError` is handled as a cache error, as step_7.md:72 expects. Pass the catalogue only to `_is_issue_eligible`. If `_filter_eligible_vscodeclaude_issues` still changes signature, list its callers in WHERE: `workflows/vscodeclaude/eligible_launch.py:129` and `issues.py:268,386`.
- pr_info/steps/step_3.md TESTS item (~line 99): add `tests/hub/test_awaiting_blocker_loop.py`, which calls `_filter_eligible_vscodeclaude_issues` and uses `load_labels_config(get_labels_config_path())`. Also add `tests/workflows/vscodeclaude/test_closed_issues_integration.py`.
- pr_info/steps/step_4.md lines ~19 and ~49: replace `approval._targets` with the real function name, `approval_targets` (`workflows/analyse_issue/approval.py`).
- pr_info/steps/step_6.md TESTS item (~line 80): add `tests/hub/test_awaiting_blocker_loop.py:118,128`. It passes a raw `labels_config` dict to `issues_to_park`, which must now get a `LabelCatalogue`.
- pr_info/steps/step_7.md TESTS item (~line 102): add the direct `StatusInfo(...)` constructions that pass `session_eligible=`, e.g. `tests/hub/core/actions/test_assign.py:38`. They must set `vscodeclaude` instead, because `session_eligible` becomes a derived property.
- pr_info/steps/step_9.md TESTS item (~line 85): add `tests/hub/core/rows/test_favourites.py:52`. It must build its data through `hub_labels`, not `dataclasses.replace(..., favourite_labels=...)`. Also update the step 5 test in `tests/config/test_label_catalogue.py` that compares `promotions()` with `get_promotions`, since step 9 deletes `get_promotions`.
- pr_info/steps/step_12.md guard rules (~line 51): add a rule that allows `catalogue_from_config(...)` only in `tests/` and inside `config/`, and flags it anywhere else in `src/` or `tools/`.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-22

**Findings**:

pr_info/steps/step_4.md:17 — medium — Step 4 deletes `get_ignore_label_names`, `ignore_labels_by_name` and `get_epic_label_names`, but its TESTS item (line 94ff) does not list `tests/config/test_label_config_ignore.py`, which imports all three (lines 11–16). That file is only updated in step 10, so step 4 ends with an import error and the checks are not green. Add it to step 4's TESTS and move its assertions to `ignore_label` / `has_epic_label` / `ignore_labels`.
pr_info/steps/step_4.md:40 — medium — "`assessment.py` … replace their `ignore_labels` set with `load_label_catalogue()`" does not give the new signature of `_issue_facts(..., ignore_labels: set[str], ...)` (assessment.py:425). Tests call it directly with `ignore_labels=set()` / `{"blocked"}`. The TESTS globs (line 108) cover `test_assessment_issue_facts.py` and `test_assessment_hold.py` but miss `tests/workflows/vscodeclaude/test_status_unknown.py:97`. State whether `_issue_facts` takes `labels: LabelCatalogue` or loads the catalogue itself, and list `test_status_unknown.py`.
pr_info/steps/step_10.md:22 — medium — In step 10, `favourite_labels` becomes a property derived from `hub_labels`, which removes the last src user of `get_favourite_label_names`. Step 10 still keeps it, and step 13 deletes it. Step 10's TESTS asks to "move assertions on the deleted helpers" in `tests/config/test_hub_labels.py`, but that helper is not deleted in step 10. Step 13's TESTS glob `test_label_config*.py` does not match `test_hub_labels.py`, so step 13 breaks it (imports `get_favourite_label_names`, `load_labels_config`, `get_labels_config_path`). Fix: delete `get_favourite_label_names` in step 10 with the other helpers, or list `test_hub_labels.py` in step 13's TESTS.
pr_info/steps/step_10.md:95 — low — `tests/config/test_issue_approve_skill_table.py` is listed with "if it uses `get_promotions`". It does use it, and it also uses `get_ignore_status_label_names` (deleted in this step) and `load_labels_config(get_labels_config_path())` (deleted in step 13). Name all three replacements: `promotions()`, `[s.name for s in ignore_labels if s.ignore_status]`, `load_label_catalogue()`.

**Decisions**:

tasks

- pr_info/steps/step_4.md TESTS item (~line 94ff): add `tests/config/test_label_config_ignore.py`, which imports `get_ignore_label_names`, `ignore_labels_by_name` and `get_epic_label_names`. Step 4 deletes all three, so the file must be updated in step 4, not step 10. Move its assertions to `ignore_label` / `has_epic_label` / `ignore_labels`, and remove the matching item from step 10.
- pr_info/steps/step_4.md (~line 40): state the new signature of `_issue_facts` (assessment.py:425). Either it takes `labels: LabelCatalogue` in place of `ignore_labels: set[str]`, or it loads the catalogue itself; pick one. Then add `tests/workflows/vscodeclaude/test_status_unknown.py:97`, which calls `_issue_facts(..., ignore_labels=...)` directly, to the TESTS item (~line 108).
- pr_info/steps/step_10.md (~line 22) and step_13.md: delete `get_favourite_label_names` in step 10 together with the other helpers that lose their last src user, and update `tests/config/test_hub_labels.py` in step 10's TESTS. Also add `tests/config/test_hub_labels.py` to step 13's TESTS, because it imports `load_labels_config` / `get_labels_config_path`, and step 13's `test_label_config*.py` glob does not match it.
- pr_info/steps/step_10.md (~line 95): list `tests/config/test_issue_approve_skill_table.py` without the 'if it uses' condition. Name all three replacements: `get_promotions` -> `promotions()`, `get_ignore_status_label_names` -> `[s.name for s in ignore_labels if s.ignore_status]`, and `load_labels_config(get_labels_config_path())` -> `load_label_catalogue()`. If the last one only breaks in step 13, add it to step 13's TESTS instead.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-22

**Findings**:

pr_info/steps/step_6.md:44 — medium — The step says a builder `ValueError` from `_apply_records` "is caught where `launch_bot` already catches the cycle's errors". That is wrong. In `hub/core/cycles/launch_bot.py:449-451`, `_apply_records` runs in the `finally` block, outside the `except` around `_dispatch_summary`, so a `ValueError` raised there escapes. The accepted outcome still holds in practice: a broken file already fails the catalogue load inside `_dispatch_summary`, that error is caught, and no park record is produced, so `_apply_records` never loads. Reword the step to say this, so the implementer neither adds a new catch nor writes a test that expects one inside `_apply_records`.

**Decisions**:

dismiss

**Changes**:

dismiss
