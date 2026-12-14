# Summary — #1835: issue timeline shows comments, workflow failure comments linked to their build

## Goal

The hub's History dialog (R-52) and its Copy as text show every issue comment as a
row: author, first line, link, a 10-line tooltip. Workflow failure / hand-off / crash
comments from trusted authors are parsed: their row reads
`❌ <title> <kind>: <Error, else Reason>` and sits under the build named in their
`**Build:**` field when that build is loaded. Comments are fetched as their own part
of the History load and fail on their own.

## Architectural / design changes

- **Format and inverse together** (`workflow_utils/failure_handling.py`): a shared
  `FAILURE_KINDS` constant, a `FailureComment` dataclass and
  `parse_failure_comment(body)` next to `build_failure_comment`. The heading prefix
  constant is shared by builder and parser. Tests build their input with
  `build_failure_comment`, so a format change breaks a test, not the hub.
- **Timeline model** (`services/issue_timeline/timeline.py`, still pure):
  - new row type `CommentEntry(at, author, body, url, trusted, failure)`, built by
    `comment_entry(data, trusted)`; the body is parsed only when `trusted`.
  - `TimelineRow = Period | StateChange | BuildEntry | CommentEntry`.
  - `BuildEntry.comments` and `Period.comments` (default `()`) hold child comments.
  - `IssueTimeline.comments_error: str | None = None` — last field, so positional
    construction with 5 arguments keeps working.
  - `build_timeline(changes, builds, now, *, comments=())`. Placement: build match by
    `(job_path, number)` parsed from the Build URL (host ignored) → else the period
    whose `[start, start + duration)` contains the time (the current period
    open-ended) → else top level. Build match wins over time.
  - Sorting: `row_sort_key` (public, reused by `render.py`) puts rows without a time
    last; at equal times period / close, then build, then comment.
- **Renderers** (`services/issue_timeline/render.py`, still pure):
  - `comment_body(comment)` returns the body or `[untrusted @login] body withheld`.
  - `row_cells(row, now, *, withhold=False)`: the text path passes `withhold=True`, so
    no untrusted body text reaches Copy as text; the hub UI shows every comment.
  - Comment rows carry `TableRow.url` (the comment on GitHub; the dialog's existing
    double-click opens it) and a plain-text tooltip of the first 10 body lines.
  - Children: a period's builds and comments merged by time; a build's comments.
  - `notes()`: `Comments: <reason>`, and "no comments (a failed request also shows
    as none — see the log)" when the events part loaded and the tree has no comment.
- **Loading** (`services/issue_timeline/load.py`): one `IssueManager` per load serves
  events and comments. A rate limit on the events request skips the comments request
  (same reason); a rate-limit pause or a constructor error sets both reasons.
  `get_trusted_commenters()` is called once per load; trust is stored on each
  `CommentEntry`.
- **Dialog** (`hub/ui/history_dialog.py`): no logic change (it already escapes
  tooltips and opens any row's `UserRole` URL); docstrings only.
- **JSON (#1838):** not merged yet — nothing to wire here. Whichever of #1835 / #1838
  lands second applies `comment_body` in the JSON serialiser.

## Decisions taken during planning

- Copy as text: one line per comment (cells + comment URL), indented under its period
  or build; not the 10-line body.
- Who cell of a parsed workflow comment: plain `bot`; other comments `human · <author>`.
- A comment after `now` goes into the running period (open-ended); top level only
  when no period runs.
- An issue with no rows and no errors shows both "no comments …" and "no history".
- Within a build or period, comments keep GitHub's order (chronological); no extra sort.

## Files

Modified (no new source modules):

| File | Change |
|---|---|
| `src/mcp_coder/workflow_utils/failure_handling.py` | `FAILURE_KINDS`, `FailureComment`, `parse_failure_comment` |
| `src/mcp_coder/services/issue_timeline/timeline.py` | `CommentEntry`, `comment_entry`, `comments` fields, `comments_error`, placement, `row_sort_key` |
| `src/mcp_coder/services/issue_timeline/render.py` | `comment_body`, comment cells / rows / text, `notes()` |
| `src/mcp_coder/services/issue_timeline/load.py` | comments part, shared manager, rate-limit skip, trust |
| `src/mcp_coder/hub/ui/history_dialog.py` | docstrings |
| `tests/workflow_utils/test_failure_comment.py` | parser tests |
| `tests/services/issue_timeline/test_timeline.py` | comment entry and placement tests |
| `tests/services/issue_timeline/test_render.py` | comment rendering and notes tests |
| `tests/services/issue_timeline/test_load.py` | comments part tests |
| `tests/hub/ui/test_history_dialog.py` | note assertions adjusted for the new note |
| `docs/hub/requirements.md` | R-52 |
| `docs/hub/data-model.md` | §4.13 |
| `docs/hub/data-inventory/issue.md` | new row: History's GitHub part (events and comments) |

## Steps

1. Failure-comment parser (`failure_handling.py`).
2. Timeline model and comment placement (`timeline.py`).
3. Rendering of comment rows and notes (`render.py`).
4. Loading the comments part (`load.py`).
5. Dialog docstrings and docs.
