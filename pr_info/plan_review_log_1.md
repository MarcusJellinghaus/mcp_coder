# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_1.md:26 — medium — `manager_args` is typed `tuple[tuple[Path, ...], dict[str, Path | str]]`, and every call site unpacks it into `PullRequestManager` / `CIResultsManager` / `IssueManager(*args, **kwargs)`. Those constructors take `project_dir: Path | None, repo_url: str | None, github_token: str | None`. I expect mypy to reject `**dict[str, Path | str]` and `*tuple[Path, ...]` against those typed parameters (I reasoned this out; no probe was run). The plan should give a return type mypy accepts, e.g. a `TypedDict(total=False)` with `project_dir: Path` / `repo_url: str`, or overloads. Otherwise steps 1 and 4 cannot pass mypy as written.
pr_info/steps/step_5.md:91 — medium — The test helper takes the `status-10:pr-created` `StatusInfo` from `make_catalogue()`. That fixture catalogue (`tests/hub/catalogue_config.py`) only has statuses 01, 01b, 02, 03, 04 and 06f — no `status-10` or `status-99f`. The plan should say where these come from: build them from the real `labels.json` via `catalogue_from_config(load_labels_config(get_labels_config_path()))`, or construct `StatusInfo` directly.
pr_info/steps/step_4.md:11 — low — The file-size fallback moves `finish_merge_outcome` / `finish_auto_merge` to `merge_finish.py`. That always ends in the blocked path: `tests/workflow_steps/test_merge_finish.py` patches `merge.apply_final_label` / `build_failure_comment` / `post_issue_comment`, and those patches would no longer reach the moved code. Re-exporting from `merge.py` also goes against the knowledge-base rule against re-exports. Name a move that existing patches don't touch, or drop the fallback.
pr_info/steps/step_1.md:79 — low — The `apply_final_label` URL test passes `issue_number=5`, so the branch-name fallback never runs. The assertion "`get_current_branch_name` not called" is therefore always true and does not test the new `isinstance(target, Path)` guard. Use `issue_number=None`.
pr_info/steps/step_1.md:75 — low — The URL-target tests for `apply_final_label`, `build_failure_comment` and `post_issue_comment` are put in `test_github_target.py`. They test other modules, so by the "test layout mirrors source" principle they belong in those modules' existing test files (e.g. `test_final_label.py`, `test_failure_handling.py`).
pr_info/steps/step_6.md:1 — low — A docs-only step of three one-line text edits is very small. The issue groups the docs with the hub action (its plan step 2), so merge this into step 5 ("merge tiny steps").

**Decisions**:

tasks

- In pr_info/steps/step_1.md (around line 26), replace the `manager_args` return type `tuple[tuple[Path, ...], dict[str, Path | str]]` with one mypy accepts when unpacked into `PullRequestManager` / `CIResultsManager` / `IssueManager`. Use a `TypedDict(total=False)` with `project_dir: Path` and `repo_url: str`, unpacked as `**kwargs`, and update the call sites described in step_1.md and step_4.md to match.
- In pr_info/steps/step_5.md (around line 91), say where the `status-10:pr-created` and `status-99f` `StatusInfo` objects come from. `make_catalogue()` in tests/hub/catalogue_config.py does not contain them. Either build them from the real labels via `catalogue_from_config(load_labels_config(get_labels_config_path()))` or construct `StatusInfo` directly in the test helper.
- In pr_info/steps/step_4.md (around line 11), drop the file-size fallback that moves `finish_merge_outcome` / `finish_auto_merge` to `merge_finish.py`. The patches in tests/workflow_steps/test_merge_finish.py target `merge.*` and would no longer reach the moved code, and re-exporting from `merge.py` breaks the no-re-exports rule. If a fallback is still needed, name a move that the existing patches don't touch.
- In pr_info/steps/step_1.md (around line 79), change the `apply_final_label` URL-target test to pass `issue_number=None`. That makes the branch-name fallback run, so the assertion that `get_current_branch_name` is not called actually tests the `isinstance(target, Path)` guard.
- In pr_info/steps/step_1.md (around line 75), put the URL-target tests for `apply_final_label`, `build_failure_comment` and `post_issue_comment` in the existing test files of those modules (e.g. test_final_label.py, test_failure_handling.py), not in test_github_target.py.
- Merge pr_info/steps/step_6.md (the three docs edits) into pr_info/steps/step_5.md and delete step_6.md. Update any step numbering or references to step 6 in the other plan files.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

`pr_info/steps/step_5.md:27` — low — The WHAT block sets `order=50`, but `RUN_VERIFY` already uses `order=50` (`menu.py:113`). The fallback in the LLM prompt (lines 9–10, "pick the next free value below 100") will therefore always apply. State the final value (e.g. `order=60`) so the spec doesn't contradict itself.

**Decisions**:

tasks

- In pr_info/steps/step_5.md (around line 27), change the WHAT block's `order=50` to a value not used by any existing menu action, e.g. `order=60`, since `RUN_VERIFY` already uses `order=50` (menu.py:113). Keep the 'next free value below 100' prompt text consistent with the value you choose.

**Changes**:

applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
