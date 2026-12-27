# Step 1 — Settle the unconfirmed points in `docs/repository-setup/github.md`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_1.md`).
Edit only `docs/repository-setup/github.md` as described below, copying the new text
verbatim. Keep the 3-space indent inside numbered item 1. Don't touch the workflow
YAML. Run the checks the project's rules require, then commit this step as one commit.

## WHERE

`docs/repository-setup/github.md`: section "Token options", numbered item 1 (permission
table, the paragraphs below it) and the "Check runs limitation" paragraph after item 2.

## WHAT

No functions. Five text edits.

**Precondition:** each "old" text below is found in the file. If one is missing, write one
line to `pr_info/.blocked.txt` naming the missing text and stop.

### 1. Administration row

Old ending of the row:

```
CodeQL default setup; auto-delete branches unconfirmed (`verify` reads `delete_branch_on_merge` from the plain repo GET; whether it needs Administration is untested) |
```

New ending:

```
CodeQL default setup |
```

### 2. Contents row

Old ending of the row:

```
(`merge.py` → PUT `/pulls/{n}/merge`) |
```

New ending:

```
(`merge.py` → PUT `/pulls/{n}/merge`); Read and write: merge-related repo settings incl. `delete_branch_on_merge` (`verify` auto-delete row); GitHub returns them only with Contents read and write. Without it, `verify` shows the row as `not accessible — token lacks Contents: Read and write`. |
```

### 3. New paragraph before the "Unconfirmed, worth testing…" list

Insert, with a blank line before and after, right above
`   Unconfirmed, worth testing with a least-privilege token:`:

```
   To find the permission an endpoint needs, call it with the token and read the
   `X-Accepted-GitHub-Permissions` response header: it lists the permissions the
   endpoint requires. A named permission may not be available for fine-grained PATs
   (see the check runs limitation).
```

### 4. "Unconfirmed, worth testing…" list

Delete only this item. Keep the other three and the following `verify does not test
write access` paragraph:

```
   - the auto-delete-branches mapping (Administration vs. plain repo GET).
```

The item before it (`whether the merge PUT needs Contents write;`) becomes the last item.
Change its trailing `;` to `.`.

### 5. Check runs limitation paragraph

Replace the whole paragraph (from `**Check runs limitation:**` up to
`` shows `could not list checks: …`. ``) with:

```
**Check runs limitation:** fine-grained PATs have no Checks permission: the check-runs
endpoints are not in GitHub's fine-grained permission list. On a private repo, use a
classic PAT with `repo` scope to list check runs. `check_branch_status` lists non-green
checks only when CI passed (or is not configured) and GitHub reports the PR as
`mergeable_state=unstable`. It reads commit statuses and check runs together, so if the
check-run call fails (403 on a private repo) neither is listed and `check_branch_status`
shows
`could not list checks: token lacks permission (Commit statuses: read; fine-grained PATs cannot read check runs)`,
or `could not list checks: token rejected (401)` when the token was rejected.
```

Keep each code span on one line, so the quoted texts stay searchable. Don't quote the
rate-limit text.

## HOW

Plain Markdown edits. No integration points.

## ALGORITHM

None.

## DATA

None.

## TESTS

- No new or changed test (the issue rules them out).
- Existing test that reads this file: `tests/cli/commands/test_define_labels_actions.py`
  (the workflow YAML must stay unchanged).
- Slow or integration tests: none.
