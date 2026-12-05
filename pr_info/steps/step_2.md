# Step 2 — Build-name parser

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> Write the tests first, then the code. Run all checks, then make exactly one commit.

## WHERE

- `src/mcp_coder/jenkins_operations/executor.py` (below `issue_pattern`)
- `tests/jenkins_operations/test_executor.py`

## WHAT

```python
class BuildName(NamedTuple):
    """Repo, issue and step of an Executor build."""
    repo: str
    issue: int
    step: str

# LABEL "<repo> - #<issue> - <step>"; display name adds " - #<build>".
BUILD_LABEL = re.compile(
    rf"^(?P<repo>.+?){_SEP}#(?P<issue>\d+){_SEP}(?P<step>.+?)(?:{_SEP}#\d+)?$"
)

def parse_build_name(text: str) -> BuildName | None: ...
```

## HOW

- New code only. `GROUP_NAME` and `BUILD_NAME` stay unchanged and keep
  their callers.
- Import `NamedTuple` from `typing`.

## ALGORITHM

```
match = BUILD_LABEL.match(text)
if match is None: return None          # test builds, "#12", ""
return BuildName(match["repo"], int(match["issue"]), match["step"])
```

## DATA

`BuildName | None`, e.g. `BuildName("mcp_coder", 12, "implement")`.

## Tests (write first)

Parametrized `test_parse_build_name`:

| Input | Expected |
|---|---|
| `"mcp_coder - #12 - implement"` (LABEL) | `BuildName("mcp_coder", 12, "implement")` |
| `"mcp_coder - #12 - implement - #345"` (display name) | same |
| `"mcp_coder - #1419 - review-plan - #3174"` | `("mcp_coder", 1419, "review-plan")` |
| `build_jenkins_label("r", "#5", "create-pr")` | `("r", 5, "create-pr")` |
| `"mcp_coder - 1567-some-branch - test"` (test build) | `None` |
| `"mcp_coder - 1567-some-branch - test - #9"` | `None` |
| `"#12"`, `""` | `None` |

## Commit

`feat(jenkins): add build-name parser for LABEL and display name`
