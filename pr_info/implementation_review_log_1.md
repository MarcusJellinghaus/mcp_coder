# review-implementation review log 1

## Round 1 — 2026-12-08

**Findings**:

`.claude/skills/jenkins_watch/SKILL.md:46` — low — The skill says the 10-min quiet limit still applies to "an entry without a Jenkins listing (no `--repo`; an unchanged bot label ends `stuck <label>`, no reason)". That case can't happen in `--issue` mode. Without `--repo`, `github_setup` returns no GitHub check, so the watch knows no label and can never end `stuck`. With `--repo`, the entry always has a listing. Only `--issues` entries without a `[coordinator.repos.*]` section keep the 10-min rule. The `stuck` row of the RESULT table in the same file ("no reason without a Jenkins listing") should say the same.

**Decisions**:

tasks

- In .claude/skills/jenkins_watch/SKILL.md around line 46, remove the claim that an `--issue` entry without a Jenkins listing (no `--repo`) ends with `stuck <label>` and no reason. That case cannot occur: without `--repo` there is no GitHub check and so no label, and with `--repo` there is always a listing. State that the 10-min quiet limit applies only to `--issues` entries whose repo has no `[coordinator.repos.*]` section. In the same file, change the `stuck` row of the RESULT table ("no reason without a Jenkins listing") so it describes the same case.

**Changes**:

applied
applied

## Round 2 — 2026-12-08

**Findings**:

`tests/jenkins_tools/test_watch_stuck.py:133` — low — `test_build_ending_on_its_start_label_is_not_m3` asserts `result is None or result.kind != "M3"`, which also passes if the rule returns something unexpected. Assert the exact result instead: `MismatchResult("waiting", "waiting: executors unknown")` for `DISPATCH` with `waiting=None`.

`tests/jenkins_tools/test_watch_stuck.py:112` — low — The table tests cover M3 only for a dispatch label. There is no row for a busy label (`status-06`) first seen before its step's build ended and read after that end, which should give M3. That is the crash case: the build ends without changing the label. Add a row for it, plus one showing that a read before the build end keeps M3 silent.

**Decisions**:

tasks

- In tests/jenkins_tools/test_watch_stuck.py around line 133, make test_build_ending_on_its_start_label_is_not_m3 assert the exact result. It currently accepts `result is None or result.kind != "M3"`. For DISPATCH with waiting=None it should assert equality with MismatchResult("waiting", "waiting: executors unknown").
- In the table tests in tests/jenkins_tools/test_watch_stuck.py around line 112, add two rows for a busy label (status-06). In the first, the label is first seen before its step's build ended and read after that end; it must yield M3, which is the crash case where the build ends without changing the label. In the second, the same label is read before the build end, and M3 must stay silent.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
