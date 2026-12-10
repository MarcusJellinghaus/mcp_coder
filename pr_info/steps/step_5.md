# Step 5 — Input parser for Add favourite… (pure)

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement **Step 5** as described in
> `pr_info/steps/step_5.md`. Write the tests first, then the code. Run mypy, ruff and
> `tests/hub/core/test_favourite_input.py` (unit filter). One commit.

## Goal

A pure `hub/core` module that turns the dialog's text into an issue key and says why an issue
can't be added. No Qt, no GitHub request.

## WHERE

- New `src/mcp_coder/hub/core/favourite_input.py`
- New `tests/hub/core/test_favourite_input.py`

## WHAT

```python
def parse_issue_input(
    text: str, shown: Sequence[RepoRef], default: RepoRef | None
) -> IssueKey | str
    """Return the issue key, or an error message."""

def lookup_message(key: IssueKey, issues: Mapping[IssueKey, IssueData]) -> str | None
    """None = open (add it); else '#123 is closed — not added' / '#123 not found in owner/repo'."""
```

## HOW

- Imports only `..model` (`IssueKey`), `..repos` (`RepoRef`) and `IssueData`.
- Accepted forms (input stripped first):
  - `123`, `#123` → `(default.full_name, 123)`; no `default` → error `no repo selected`.
  - `repo#123` (no `/`) → match against `shown` only: casefolded section name (`ref.name`) or
    casefolded repo part of `ref.full_name`; none → `unknown repo 'x'`; several distinct refs →
    `ambiguous repo 'x'`.
  - `owner/repo#123` → `(ref.full_name, 123)` when a shown ref matches casefolded, else the text as
    typed (lookup then reports `not found in owner/repo`).
  - URL `https://github.com/<owner>/<repo>/issues/<n>`: tolerate `#issuecomment-…` / any
    fragment, a query string and a trailing `/`; `/pull/<n>` → `pull requests can't be added`.
  - Anything else → `not an issue: '<text>'`.
- Number must be a positive integer.
- `lookup_message` explains "not found": the repo is not configured or hidden, it's a pull
  request number, or the issue closed before the last full refresh (full refreshes list open
  issues only). The message text is just `#123 not found in <owner/repo>`.

## ALGORITHM

```text
text = text.strip()
if text starts with http(s)://: url = urlsplit(text); parts = url.path.strip("/").split("/")
    host must be github.com; parts == [owner, repo, "issues", n] -> canonical(owner/repo, n)
    parts[2] == "pull" -> error; else -> not an issue
m = re.fullmatch(r"(?:(?P<repo>[^#\s]+)#|#)?(?P<num>\d+)", text)  -> no match: not an issue
repo absent -> default; repo with "/" -> canonical full name; repo without "/" -> match shown (unique)
```

## DATA

- Return `IssueKey` (`(full_name, number)`) on success, `str` (error) otherwise; callers check
  `isinstance(result, str)`.
- `lookup_message` messages: `#{n} is closed — not added`, `#{n} not found in {full_name}`.

## Tests (write first)

`tests/hub/core/test_favourite_input.py` with two shown refs (`make_repo_ref`):
- `123`, `#123`, ` 123 ` with default; without default → error.
- `repo#123` by section name and by repo part, case-insensitive; unknown → error; ambiguous
  (two refs matching the same short name) → error.
- `owner/repo#123` casefolded → registry spelling; unknown owner/repo → key as typed.
- issue URL; with `#issuecomment-1`; with `?x=1`; with trailing `/`.
- PR URL refused; non-GitHub URL refused; garbage (`abc`, `#`, `#0`, `owner/repo#x`) refused.
- `lookup_message`: open → `None`; closed → closed message; missing → not found message.
