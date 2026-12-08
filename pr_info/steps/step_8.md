# Step 8 — Docs

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_8.md`) only: update the hub docs to match the implementation of steps 1–7. No code changes. Run the formatter (no-op expected) and make exactly one commit.

## WHERE / WHAT

- `docs/hub/open-decisions.md` D-19:
  - standard folder `<workspace_base>/<sanitize_folder_name(section)>_repo` (the `_repo` suffix keeps it apart from issue folders `<name>_<n>[-folderN]`);
  - Open session uses the sibling `prepare_and_launch_repo_session` (`workflows/vscodeclaude/repo_session.py`) on a private core shared with `prepare_and_launch_session` — not "reuses `prepare_and_launch_session` with the issue optional";
  - existing git standard folder skips `setup_git_repo` and setup commands (remote check, session files rewritten) — not "`setup_git_repo`, unchanged";
  - `local_path` is open-only (VS Code on the clone; nothing written, no git, the user starts Claude) and Verify is disabled there — not "used as is" / "Run verify with `--project-dir`".
- `docs/hub/data-model.md`:
  - the `RepoRef(...)` signature (line ~23) gains `local_path`;
  - the `local_path` row (~202): open-only, no git setup, Verify disabled;
  - the repo-folder row (~203): `<workspace_base>/<sanitize_folder_name(section)>_repo`;
  - the `chore_label` rows (~201, ~398): key `repo_extras.<name>.chore_label`.
- `docs/hub/data-inventory/hub-memory-and-settings.md` (~44): key `repo_extras.<name>.chore_label` (not `repos.<name>.chore_label`); drop the §4.1 vs §4.12 remark.
- `docs/hub/data-inventory/repo.md`: `local_path` row (~31) → open-only, read into `RepoRef.local_path`; standard-folder row (~32) → `_repo` suffix, cloned on first Open, existing git folder not pulled; folded note (~10) no longer says "`local_path` used as is".
- `docs/hub/data-inventory/session.md` (~50): no-issue sessions are not recorded; folder per the rows above.
- `docs/hub/requirements.md` R-104: for a repo with `local_path`, Open session only opens VS Code on the clone.

## Check

Search `docs/hub` for `sanitized repo`, `repos.<name>.chore_label`, `used as is` — none left that contradict the implementation.
