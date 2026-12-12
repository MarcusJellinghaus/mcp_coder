# review-plan review log 1

## Round 1 — 2026-12-12

**Findings**:

pr_info/steps/summary.md:37 — high — This contradicts the issue's "Invalid values" decision. The issue gives exit 1 for a wrong TOML type only in the single-key form ("exit 1 for a single key"), and exit 1 "in every form" only for an unparseable `config.toml`. In the `--json`, section and all-keys forms, an invalid key must show `"source": "default"` plus a `"warning"` naming the bad value. As planned, one mistyped readable key (e.g. `dispatch_delay_seconds = "15"`) makes #1795's `mcp-coder config get --json` fail as a whole, so the skill falls back to defaults for every key.

pr_info/steps/step_3.md:34 — high — The algorithm reads every matched key in one `get_config_values` call, which raises `ValueError` on the first wrong-typed key. Per-key handling is needed instead: call `load_config()` once so a parse error still raises (exit 1). Then read each key on its own. Re-raise when the selector names exactly one key. Otherwise catch the `ValueError` and use `helper(None)` with `source="default"` and the error text as the `"warning"`. Update the Raises docstring (lines 22–23) and the wrong-type test (line 49) to match.

pr_info/steps/step_6.md:76 — medium — The test expects exit 1 for a wrong type in the section and `--json` forms, which encodes the behaviour that contradicts the issue. Only the single-key form should exit 1. The section and `--json` forms should exit 0, print the default, write the warning to stderr, and have the JSON entry carry `"source": "default"` plus `"warning"`.

pr_info/steps/summary.md:32 — medium — The exit-code summary ("`1` wrong TOML type … (every form …)") repeats the same deviation. It also defines step 6's error handling (`step_6.md:46`), so it must be corrected together with the findings above.

**Decisions**:

tasks

- Fix pr_info/steps/summary.md:32-37 so the exit-code summary and the 'Invalid values' description match the issue. Exit 1 applies in every form only when config.toml cannot be parsed. A wrong TOML type gives exit 1 only in the single-key form. In the section, all-keys and --json forms, an invalid key falls back to its default with "source": "default" and a "warning" naming the bad value, and the exit code is 0. Change the error handling in step_6.md:46 to match.
- Change the algorithm in pr_info/steps/step_3.md:34 to handle keys one at a time. Call load_config() once so a parse error still raises. Then read each matched key separately. Re-raise the ValueError when the selector names exactly one key. Otherwise catch it and use helper(None), with source="default" and the error text as "warning". Update the Raises docstring (step_3.md:22-23) and the wrong-type test (step_3.md:49) to match.
- Update the test in pr_info/steps/step_6.md:76. With a wrong type, the single-key form exits 1. The section and --json forms exit 0, print the default and write the warning to stderr. Their JSON entry carries "source": "default" and "warning".

**Changes**:

applied
applied
applied
applied

## Round 2 — 2026-12-12

**Findings**:

pr_info/steps/summary.md:37 — medium — The plan contradicts itself on `config get <key> --json` when that key has the wrong TOML type. `summary.md:37` says the `--json` forms fall back to the default with a warning and exit 0. But `step_3.md:40` sets `single = selector in READABLE`, which ignores `--json` and re-raises, giving exit 1. Pick one behaviour and state it in summary.md:32/37 and step_6.md:46–48. Then add a `config get epic_run.lanes --json` wrong-type case to the tests at step_6.md:78.

**Decisions**:

tasks

- Resolve the contradiction about `config get <key> --json` with a wrongly typed key. Keep the step_3.md:40 rule: `single = selector in READABLE`, so a single named key re-raises and exits 1 whatever the output format. Change the wording in pr_info/steps/summary.md:32 and :37 and in step_6.md:46-48 to match. Only the section and all-keys forms, with or without --json, fall back to the default with `"source": "default"` and a `"warning"`, and they exit 0.
- Add a test case to pr_info/steps/step_6.md:78: `config get epic_run.lanes --json` with a wrong TOML type exits 1 and writes the error to stderr.

**Changes**:

applied
applied
applied

## Round 3 — 2026-12-12

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
