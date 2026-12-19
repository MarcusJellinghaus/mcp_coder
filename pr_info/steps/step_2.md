# Step 2 — Comment helpers (`comments.py`)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Write the tests first, then the code. Keep `comments.py` free of GitHub
> requests: it only works on comment data it is given. One commit for this step.

## WHERE

- `src/mcp_coder/workflows/analyse_issue/comments.py` — new.
- `tests/workflows/analyse_issue/test_comments.py` — new.

## WHAT

```python
SUMMARY_MARKER_PREFIX = "<!-- analyse-issue:summary last-read="
RERUN_MARKER = "<!-- analyse-issue:rerun -->"

@dataclass(frozen=True)
class RunSummary:
    answer_urls: list[str]          # trusted new comments passed to the LLM
    comments_read: int              # all comments fetched this run
    last_read_id: int | None        # max id of the fetched comments, None if none
    open_questions: int
    questions_left_out: int
    unreadable_links: list[int]
    unlisted_links: list[int]       # over the cap, named by number only
    blockers_unreadable: bool
    checkout_changed: bool          # changed, or could not be checked
    other_base_branch: str | None   # issue's base branch when it differs from the checkout

def summary_marker(last_read_id: int | None) -> str
def find_last_read(comments: list[CommentData], token_user: str) -> tuple[bool, int | None]
def is_bot_comment(body: str) -> bool
def new_answers(comments: list[CommentData], last_read_id: int | None,
                trusted: frozenset[str]) -> list[CommentData]
def last_read(comments: list[CommentData]) -> int | None
def summary_comment(summary: RunSummary) -> str
def rerun_comment(issue_number: int) -> str
```

## HOW

- `CommentData`, `is_trusted_author` from `mcp_coder.mcp_workspace_github`.
- `parse_failure_comment` from `mcp_coder.workflow_utils.failure_handling`.

## ALGORITHM

- `summary_marker`: `f"{SUMMARY_MARKER_PREFIX}{id or 'none'} -->"`.
- `find_last_read`: scan comments from newest to oldest; the first one whose
  `user` equals `token_user` (case-insensitive) and whose body holds a summary
  marker wins → `(True, parsed id or None)`; none → `(False, None)`. A rerun
  marker is not a summary marker.
- `is_bot_comment`: summary marker or `RERUN_MARKER` in body, or
  `parse_failure_comment(body) is not None`.
- `new_answers`: keep comments with `id > last_read_id` (all when `None`),
  `is_trusted_author(user, author_association, trusted)` and not
  `is_bot_comment(body)`, in API order.
- `last_read`: `max(c["id"] for c in comments)` or `None`.
- `summary_comment`: heading `## 🤖 Issue analysis`, then fixed-text lines:
  comments read and the URLs of the answers used; open questions left (and
  "N more points were left out" when > 0); "Linked issues that could not be
  read: #a, #b"; "Linked issues not read (limit): #c"; "The list of blockers
  could not be read."; "The checkout changed during the analysis or could not
  be checked."; "The issue sets base branch `x`; the analysis read the current
  checkout."; last line `summary_marker(last_read_id)`. Lines whose value is
  empty are left out. Never include comment bodies or titles.
- `rerun_comment`: fixed text "The issue body changed while the analysis ran.
  Nothing was written. Please run `mcp-coder analyse-issue <N>` again." —
  number inserted — plus `RERUN_MARKER`.

## DATA

- `find_last_read` → `(has_summary_comment, last_read_id)`.

## Tests (write first)

- Marker round trip for an id and for `none`.
- `find_last_read`: marker by another user ignored; newest marker wins; rerun
  comment is not a summary; no comments → `(False, None)`.
- `is_bot_comment`: summary, rerun and a `build_failure_comment` body → True;
  a normal answer → False.
- `new_answers`: drops untrusted authors, bot comments and ids ≤ last read;
  `None` keeps all trusted.
- `summary_comment`: contains the marker as last line; omits empty lines; never
  contains a comment body passed in a fixture.
- `rerun_comment` contains `RERUN_MARKER` and no summary marker.
