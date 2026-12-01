# review-plan review log 1

## Round 1 — 2026-12-01

**Findings**:

pr_info/steps/step_4.md:67 — medium — The initial-read bullet doesn't restore today's `next_read = start + GITHUB_READ_MINUTES*60` (jenkins_watch.py:371) on each `repo.next_read`. Without it, `next_read` stays `0.0` under `--watch-only` or when builds are running at start, so the first poll reads GitHub at once (today it waits 5 min). That breaks "no behaviour change"; say explicitly that every repo gets `next_read = start + interval` after the start check or look-back.
pr_info/steps/step_5.md:34 — medium — An entry missing from the issue cache should be "watched through its build logs only", but nothing excludes it from the stuck check (`repo.ok and entry.shown`, step_4.md:79) or from the idle rule (`r.ok and e.shown`, step_4.md:83). A shown log label can then fire `stuck` or block `idle` forever, unlike single mode, where a missing issue sets `github_ok=False`. Skip `entry.missing` in both rules and add a test.
pr_info/steps/step_1.md:13 — medium — The `read_issues` tests (module `jenkins_watch_labels`) go into `test_jenkins_watch_issues.py`, which breaks "test structure mirrors source structure". Append them to `tests/tools/test_jenkins_watch_labels_github.py` instead: adding tests doesn't change existing ones.
pr_info/steps/step_2.md:13 — medium — The `look_back(names=…)` tests (module `jenkins_watch_since`) go into `test_jenkins_watch_issues.py` instead of `tests/tools/test_jenkins_watch_since.py`. Same mirror-structure violation.
pr_info/steps/step_5.md:31 — low — When `options.pattern is None`, the start line `watching {target} in …` (jenkins_watch.py:379) still prints "watching all builds in the whole server". The plan doesn't adapt it for list mode without a listing.
pr_info/steps/step_5.md:33 — low — The GitHub-check-failed line still says "retrying every {GITHUB_READ_MINUTES} min" (jenkins_watch.py:264). In list mode the retry is 2 min, so the message is wrong unless it uses the active interval.
pr_info/steps/step_5.md:28 — low — Builds mapping to no entry are "ignored" in `owners()`, but poll problem detection iterates all `changed` builds (jenkins_watch.py:396). Problem detection should use owned builds only, or `RESULT: problem` can name no entry in list mode.
pr_info/steps/step_6.md:33 — low — `--since` now works with `--issues`, but its argparse help ("all builds only", jenkins_watch.py:532) and error text are not updated. Step 7 covers only the docstring, the wrapper usage lines and internal.md, so the CLI help ends up wrong.
pr_info/steps/step_7.md:12 — low — `tools/jenkins_watch.py` is 608 lines and steps 5–7 all add to it. Only step 4 (≈680 trigger) and step 5 carry a size guard; steps 6 and 7 need the same ≤ 750 check, with a fallback of moving helpers into `jenkins_watch_issues.py`.

**Decisions**:

tasks

- In pr_info/steps/step_4.md (initial-read bullet near line 67): state explicitly that after the start check or look-back, every repo gets `repo.next_read = start + GITHUB_READ_MINUTES*60` (matching today's jenkins_watch.py:371), so the first poll does not read GitHub immediately under `--watch-only` or when builds are running at start.
- In pr_info/steps/step_5.md (near line 34) and the rules in step_4.md (lines ~79 and ~83): exclude entries with `entry.missing` from both the stuck check and the idle rule, and add a test step confirming that a missing-from-cache entry with a shown log label neither fires `stuck` nor blocks `idle`.
- In pr_info/steps/step_1.md (line ~13): put the `read_issues` tests in `tests/tools/test_jenkins_watch_labels_github.py`, appended after the existing tests, instead of `test_jenkins_watch_issues.py`.
- In pr_info/steps/step_2.md (line ~13): put the `look_back(names=...)` tests in `tests/tools/test_jenkins_watch_since.py` instead of `test_jenkins_watch_issues.py`.
- In pr_info/steps/step_5.md (near line 28): limit poll problem detection (jenkins_watch.py:396) to builds that `owners()` maps to an entry, so in list mode `RESULT: problem` always names an entry. Add a test with an unowned failing build.
- In pr_info/steps/step_5.md (near lines 31-33): in list mode, change the start line (jenkins_watch.py:379) so it doesn't say 'all builds in the whole server' when `options.pattern is None`. Make the GitHub-check-failed message (jenkins_watch.py:264) state the retry interval that is actually active, not always `GITHUB_READ_MINUTES`.
- In pr_info/steps/step_6.md (near line 33): update the `--since` argparse help (jenkins_watch.py:532, currently 'all builds only') and its related error text so they say `--since` works with `--issues`.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-01

**Findings**:

pr_info/steps/step_7.md:12 — medium — Step 7 adds roughly 20 docstring lines to `tools/jenkins_watch.py` but allows no code changes, so it has no way out if the file passes 750 lines. Step 4 only acts at about 680 lines, and steps 5 and 6 each add about 20–30 lines, which leaves almost no room for step 7. Lower step 4's trigger (for example to about 640) so steps 5–7 fit under 750, or let step 7 move helpers into `jenkins_watch_issues.py`.
pr_info/steps/step_3.md:97 — low — With `--repo x`, bare entries look up their section again by URL (`sections.get(key[0])`, first match wins). If another section has the same `repo_url`, its name becomes the display-name prefix instead of `x`. The issue says `--repo` names the section for bare entries, so take the prefix straight from `--repo`.
pr_info/steps/step_4.md:73 — low — `result("problem", hit=their owners)` does not say to remove repeats. If one entry has two failing builds in the same poll, the result would read `problem 1490,1490`. Remove repeated owners and keep the list order.

**Decisions**:

tasks

- In pr_info/steps/step_3.md (near line 97): when `--repo x` is given, use `x` itself as the display-name prefix for bare entries. Don't look up the section again by URL (`sections.get(key[0])`), so a second section with the same `repo_url` can't supply the prefix. Add a test where two sections share a `repo_url`.
- In pr_info/steps/step_4.md (near line 73): remove repeated owners from `result("problem", hit=...)` and keep their first-seen order, so two failing builds of one entry in the same poll give `problem 1490`, not `problem 1490,1490`. Add a test for this case.

**Changes**:

applied
applied

## Round 3 — 2026-12-01

**Findings**:

`pr_info/steps/step_6.md:58` — low — The ALGORITHM chooses list mode with `if args.issues:`, but HOW (lines 38–41) uses `args.issues is not None`. With `--issues ""`, the `--repo` and `--since` checks pass and the run then drops into all-builds mode without an error. `setup_issues` would raise "no entries" for that input, so test `is not None` in both places.

**Decisions**:

dismiss

**Changes**:

dismiss
