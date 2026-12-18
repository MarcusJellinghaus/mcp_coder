# Step 2 — PR cell: one combined comment count

## LLM prompt
Read `pr_info/steps/summary.md` and this file. Implement step 2 only: the PR cell's
`comments` flag counts conversation comments plus "Comment" reviews (from step 1's
`PrHealth.trusted_comment_reviews`), tests first. One commit.

## WHERE
- `src/mcp_coder/hub/core/assess/pr_cell.py` — `_review_flags`
- `tests/hub/core/assess/test_pr_cell_comment_reviews.py` (new; `test_pr_cell.py` is near
  the file-size limit)
- Docs: `docs/hub/data-inventory/pr.md` (comment count includes "Comment" reviews)

## WHAT
- `_review_flags(health: PrHealth) -> list[PrFlag]` — unchanged signature.
- Optional private helper `_comment_source(dated: str, comments: int, reviews: int) -> str`.

## HOW
Reuse `_count_flag("comments", total, source, "comment", "comments")` with a composed
`source`; the filter value stays `comments`, the cell text stays `N comments`.

## ALGORITHM
```
comments = health.trusted_comments or 0
reviews = health.trusted_comment_reviews or 0
total = comments + reviews (None when both None)
parts = ["N comment(s)" if comments, "M review comment(s)" if reviews]
source = f"{comments_dated} ({', '.join(parts)})" when reviews else comments_dated
flags += _count_flag("comments", total, source, "comment", "comments")
```

## DATA
Tooltip example: `3 trusted, newer than the last review round (2 comments, 1 review
comment)`. Without reviews the tooltip is unchanged (`2 trusted, ...`).

## Tests (write first)
- Only conversation comments → existing text and tooltip unchanged.
- 2 comments + 1 review → cell `3 comments`, filter value `comments`, tooltip names both.
- Only a "Comment" review → `1 comment`, tooltip `1 review comment`.
- PR row (no issue) with handled watermark → source says "newer than marked handled".
- `merge_ready` is False when `trusted_feedback` comes from a "Comment" review only.

## Docstring
`_review_flags`: the handled watermark filters comments and "Comment" reviews; the
`comments` flag counts both.
