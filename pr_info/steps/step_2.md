# Step 2 — `mcp-coder watch --follow FILE --important-only`

## LLM prompt

> Read `pr_info/steps/summary.md` (section 2 and "Architectural / design changes") and this file. Implement Step 2 only: write the tests below first, then add the `NOISE` filter to `utils/watch_follow.py` and the `--important-only` flag to the `watch` CLI. Update the contract's `--follow` row and follower paragraph and the CLI reference. One commit; all checks pass.

## WHERE

- `src/mcp_coder/utils/watch_follow.py` (stdlib only, imports nothing from `mcp_coder`; keep it so)
- `src/mcp_coder/cli/commands/watch.py`
- `tests/utils/test_watch_follow.py`
- `tests/cli/commands/test_watch.py`
- `tests/hub/core/watch/test_scenarios_epic.py` (contract test of `NOISE`)
- `docs/hub/watch-contract.md`, `docs/cli-reference.md`

## WHAT

`watch_follow.py`:

```python
NOISE = re.compile(
    r"^(?:\[\d\d:\d\d:\d\d\] (?:still |running |(?:\S+ )?(?:label|waiting): )|  label: )"
)
"""Lines ``--important-only`` hides: quiet and heartbeat lines, build starts, label and waiting lines."""

def follow(
    file: Path,
    sleep: Callable[[float], None] = time.sleep,
    parent_alive: Callable[[], bool] | None = None,
    *,
    important_only: bool = False,
) -> int:
```

`watch.py`:

```python
parser.add_argument(
    "--important-only",
    action="store_true",
    help="With --follow: hide quiet, label, waiting and build-start lines",
)
```

## HOW

- **Not** in `WATCH_DEFAULTS`: `--follow` rejects every option listed there, and `test_other_options_cover_every_default` pins that dict.
- `validate_watch`: `if args.important_only and args.follow is None: parser.error("argument --important-only: needs --follow")`.
- `execute_watch`: `return follow(args.follow, important_only=args.important_only)`.
- In `follow`'s line loop, print a line only when `EVENT.match(line) and not (important_only and NOISE.match(line))`. The cursor still moves past every line, so hidden lines reset `idle` as before. Leave the existing cursor and idle code unchanged.
- Module docstring and `Usage:` mention `[--important-only]` and that hidden lines still count as new lines for the idle limit.

## ALGORITHM

```
for each complete line:
    if EVENT.match(line) and not (important_only and NOISE.match(line)):
        print(line)            # OSError handling as today
    cursor += len(raw) + 1     # every line, printed or hidden
    if RESULT.match(line): code = 0; break
idle = 0 if cursor > start else idle + 1   # unchanged
```

## DATA

- `follow` returns the same exit codes (0, 1, 3).
- `args.important_only: bool`, default `False`.

## TESTS (write first)

`tests/utils/test_watch_follow.py`:
1. `important_only=True` on a file with these lines:
   - `still watching`, a `running` build line, `43 label: …`, `label: none`, `  label: A → B`, `43 waiting: …`, `still running #1 …`;
   - `watching 43; 0 builds known`, a `failure` build line, `43 next: …`, `43 PR created`, `note: …`, `Jenkins error: x`, `jenkins-down: x`, `jenkins-back`, `GitHub check failed: …`, `GitHub check works again`, `EVENT: waiting …`, `EVENT: heartbeat 43`, `RESULT: done 40`.

   Output: exactly the second group, in order. Exit 0.
2. Hidden lines reset the idle limit: monkeypatch `IDLE_LIMIT_SECONDS` small (as the existing idle test does). A `sleep` fake appends one hidden line (`still watching`) per poll for longer than the limit, then a `RESULT:` line → exit 0, not 3.
3. Without the flag the same file prints every timestamped and `  label:` line, as today. The existing tests cover this; leave them unchanged.

`tests/cli/commands/test_watch.py`:
- Parser defaults test: add `assert args.important_only is False`.
- `--important-only` without `--follow` → exit 2, stderr contains `--important-only`.
- `--follow f.out --important-only` passes `validate_watch`.
- Dispatch: `_execute("--follow", str(file), "--important-only")` on a file with `[10:00:00] still watching` and a `RESULT:` line prints only the `RESULT:` line.
- `test_follow_crash_exit_1`: let the `crash` fake accept `**kwargs`, since `follow` is now called with `important_only=`.

`tests/hub/core/watch/test_scenarios_epic.py`, contract test next to `test_wc71_log_label_then_read_gives_an_event`:
- Run the same scenario.
- Assert `[normalise(l) for l in harness.out if not watch_follow.NOISE.match(l)]` equals, in this order (as in `test_wc71_log_label_then_read_gives_an_event`): `watching 43; 1 builds known`, the `success` build line, `43 next: …`, the `your-turn` and `nothing-left` events.
- So the `running` line, both `label:` lines and the quiet line are hidden.

Second contract test, for the two patterns WC-71 does not print, parametrised over two existing scenarios run as their tests do:
- the heartbeat scenario of `test_wc74_heartbeat_once_per_interval`: its `still <build line>` line is hidden, `EVENT: heartbeat 43` passes;
- the waiting scenario of `test_wc75_waiting_event_once_per_wait`: its `43 waiting: …` line is hidden, `EVENT: waiting 43 …` passes.

For each, assert that at least one line of `harness.out` matches `NOISE` for that pattern (so the scenario really printed it), that no line containing `waiting:` or starting `still ` survives the filter, and that every `EVENT:` line survives.

Together these keep each `NOISE` pattern (`still …`, `running`, both `label:` forms, `waiting:`) matching the formatters' real lines, as the existing `EVENT` / `RESULT` regex tests do. Import `watch_follow` and `normalise` as the other scenario modules do.

Slow / integration tests: none.

## Docs

- `docs/hub/watch-contract.md`:
  - `--follow FILE` options row: add "`--important-only` (only with `--follow`, else exit 2) hides `still …`, `running` build, `label:` and `waiting:` lines (`NOISE`); hidden lines still count against the 35-min limit".
  - Follower paragraph under the line formats: name `NOISE` and that a test keeps it matching the formatters' lines.
  - Same paragraph, the sentence "Both skills parse the `RESULT:`, `EVENT:`, `label:`, `next:`, `waiting:` and `note:` lines": add that `/epic_run` follows with `--important-only`, so it never receives the `label:` and `waiting:` lines (it acts on `EVENT:` / `RESULT:` only); `/jenkins_watch` gets all of them.
- `docs/cli-reference.md`, `watch` section:
  - synopsis: `mcp-coder watch --follow FILE [--important-only]`;
  - one sentence on what the flag hides, and that it is only valid with `--follow`.
