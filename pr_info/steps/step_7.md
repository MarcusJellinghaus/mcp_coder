# Step 7 — Classifier into `jenkins_tools`

## LLM prompt

Read `pr_info/steps/summary.md`, then implement this step (`pr_info/steps/step_7.md`)
only. TDD: move/write the tests first, then the code. Run the summary's checks, then commit.

## WHERE

- New: `src/mcp_coder/jenkins_tools/classify_logs.py` (from `tools/jenkins_classify_logs.py`)
- Launcher (rewritten): `tools/jenkins_classify_logs.py`
- Unchanged: `tools/jenkins_issue_patterns.toml`
- Modified: `vulture_whitelist.py` (path comment for `fixture_patterns`)
- Tests: move `tests/tools/test_jenkins_classify_logs.py` → `tests/jenkins_tools/test_classify_logs.py`;
  extend `tests/tools/test_jenkins_launchers.py`

## WHAT

```python
def main(argv: list[str] | None = None, default_patterns: Path | None = None) -> int: ...
def target_repo(display_name: str) -> str: ...   # uses LABEL_SEPARATOR
```

Launcher:

```python
import sys
from pathlib import Path

from mcp_coder.jenkins_tools.classify_logs import main

if __name__ == "__main__":
    sys.exit(main(default_patterns=Path(__file__).with_name("jenkins_issue_patterns.toml")))
```

## HOW

- Move the code one-to-one; delete `DEFAULT_PATTERNS`; `INDEX_FILENAME` comes from
  `mcp_coder.jenkins_operations.log_files`.
- `--patterns`: `default=default_patterns`, `required=default_patterns is None`; help
  `"TOML signatures file (default: jenkins_issue_patterns.toml next to the launcher)"`.
- `target_repo`: `repo, sep, _ = display_name.partition(LABEL_SEPARATOR)` — same result
  for every name (text before the first `" - "`, `""` without one), including
  coordinator-test builds whose identifier is a branch.
- Add `Returns:` sections where `DOC201` asks. Module docstring: drop "this script",
  reference `tools/jenkins_issue_analysis.md` as today.

## ALGORITHM

```
parser.add_argument("--patterns", type=Path, default=default_patterns,
                    required=default_patterns is None, help=...)
args = parser.parse_args(argv)
patterns = load_patterns(args.patterns)  # errors -> 1, as today
read index, tag rows, write rows, print report  # unchanged
```

## DATA

Exit codes unchanged: 0 ok / empty index, 1 unreadable patterns/index/logs, 2 argparse.

## Tests (first)

- Moved tests import `from mcp_coder.jenkins_tools import classify_logs`;
  `PATTERNS = Path(__file__).resolve().parents[2] / "tools" / "jenkins_issue_patterns.toml"`
  replaces `DEFAULT_PATTERNS`; `main` calls pass `default_patterns=PATTERNS`.
- New: `main(["--logdir", str(tmp_path)])` without a default and without `--patterns`
  exits 2.
- Existing `target_repo` cases stay green.
- Launcher smoke test: patch `classify_logs.main` with a recorder returning 7; assert
  `SystemExit(7)` and that the recorded `default_patterns` is an existing file named
  `jenkins_issue_patterns.toml`.

## Commit

`refactor(jenkins_tools): move the log classifier into src`
