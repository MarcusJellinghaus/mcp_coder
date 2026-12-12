# Step 2 — split `tests/hub/core/test_publish.py`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_2.md`.
> This is a pure move: cut and paste whole top-level statements unchanged. The
> only allowed edits are imports, new-file docstrings, and the helper copies
> listed below. Make one commit.

## Precondition

The anchors named below exist in `tests/hub/core/test_publish.py`. If any anchor
is missing, write one line to `pr_info/.blocked.txt` and stop.

Before cutting, run `--collect-only -q -n 0` on `tests/hub/core/test_publish.py`
on the current branch and record that count (N). N is the binding baseline.

## WHERE

- Modify: `tests/hub/core/test_publish.py`
- Create: `tests/hub/core/test_publish_favourites.py`, `tests/hub/core/test_publish_globals.py`

## WHAT

**Favourites block** → `test_publish_favourites.py`: from `_favourite_publish`
(line ~381) to `test_show_favourites_off_has_no_favourites_group` (line ~470).
It holds 4 tests and the helpers `_favourite_publish` and `_show_favourites_publish`.

**Globals block** → `test_publish_globals.py`: from `test_globals_me_footer_and_repo_states`
(line ~533) to `test_config_error_gives_no_launch_repos` (line ~700). It holds the
globals, footer, staleness (`_stale_state`), hidden repo and launch repos
(`LAUNCH_ON`) tests: 8 in total.

**Stays** in `test_publish.py`:
- lines 1–~380 (pre-assess, rows/scope, `test_favourite_label_never_triggers_a_session_or_bot_run`, inline action)
- `test_empty_link_index_without_builders` through `test_contributor_treats_a_changed_status_as_just_seen`
- `test_each_column_filter_reads_its_own_column`

The module docstring stays unchanged.

**Copied** unchanged, in the original's order:

| Helper | favourites | globals |
|---|---|---|
| `REGISTRY`, `KEY1` | ✓ | ✓ |
| `KEY2` | ✓ | — |
| `Calls` (with `@dataclass`) and `fixture_calls` (with `@pytest.fixture(name="calls")`) | ✓ | ✓ |
| `FakeContributor` (with `@dataclass(frozen=True)`) | — | ✓ |
| `_view`, `_inputs`, `_registries` | ✓ | ✓ |

Do not copy `AGE`, `_status_from_labels`, `STATUS`, `_status_row` or `_session`.

**Docstrings:**
- `test_publish_favourites.py`: `"""Tests for hub.core.publish: favourites grouping in ``build_snapshot``."""`
- `test_publish_globals.py`: `"""Tests for hub.core.publish: globals, footer, staleness and launch repos of the snapshot."""`

## HOW

Layout of each new file:
1. docstring
2. verbatim copy of the original import block (`from __future__` … `from tests.hub.conftest import (...)`)
3. copied helpers
4. moved block

`calls` stays a file-local fixture. Do not put it in a conftest (see the issue's Decisions).

## ALGORITHM

```
cut favourites block -> test_publish_favourites.py; cut globals block -> test_publish_globals.py
add docstring + import block + copied helpers on top of each new file
run_ruff_fix(select=["F401"], target_directories=["tests/hub/core"]); run_format_code
collect-only -q -n 0 on the three files -> counts must add up to the recorded N
check_file_size(max_lines=650) lists none of them; run the project's checks; commit
```

## DATA

- Reference test counts at e6109646: `test_publish.py` 15, `test_publish_favourites.py` 4,
  `test_publish_globals.py` 8 (N = 27). If tests were added upstream, a mismatch with
  these figures is expected; the check is the sum against the recorded N. Never
  change the moved code to make the numbers match.
- Expected sizes: about 460, 200 and 300 lines.

## Commit

`refactor(tests): split hub test_publish.py into favourites and globals files`
