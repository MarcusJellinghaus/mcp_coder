# review-plan review log 1

## Round 1 — 2026-12-08

**Findings**:

pr_info/steps/step_1.md:85 — high — The regex and the "escaped text" example in the updater **Re-check** bullet contain literal invisible characters (U+FEFF, U+200B, U+200D, U+2060), which `search_files` confirms. Line 86 reads "the escaped text `<literal BOM>` is fine", which contradicts itself, and inserting it verbatim puts a real BOM and zero-width characters into a deployed agent file. This is the exact JSON-decoding trap described in the issue's comment. Fix: write the regex as backslash-escape text (`[\ufeff\u200b-\u200d\u2060]`), and tell the implementer to double the backslashes in `edit_file`/`save_file` arguments.
pr_info/steps/step_1.md:50 — medium — The ALGORITHM block has the same literal invisible characters in the `search_files` pattern. Replace them with the escaped spelling, or name the characters in words.
pr_info/steps/step_1.md:211 — high — Checks never search the four edited files for invisible characters. A decoded BOM or zero-width character from the step above would pass every listed test unnoticed. Add a `search_files` check with an escaped-character regex over the four files, expecting no matches.
pr_info/steps/step_1.md:74 — medium — The issue's comment from 2026-12-08 asks for an updater rule that the edit set leaves out: never type escape sequences for invisible characters into tool arguments, and name them in words (e.g. "U+FEFF") instead. Add it as an updater bullet next to **Draft** / **Re-check**.
pr_info/steps/step_1.md:157 — medium — "Unmeasured runtime questions … send it to the next analyst round" plus step 6 "also loops" (line 171) gives no fallback for when the analyst reports that the question could not be measured. The supervisor would loop until the round-5 safety valve. Add: if the analyst reported it as not measurable, escalate it to the user as an analytical question.
pr_info/steps/step_1.md:138 — low — The text appended to Workflow step 1 leaves the existing sentence "Tell the engineer to verify every factual claim in the issue" unqualified earlier in the same paragraph. As a result the paragraph tells the supervisor both "verify everything" and "only the changed sections". Qualify the existing sentence with "in round 1" instead of only appending text.

**Decisions**:

tasks

- pr_info/steps/step_1.md:85-86: remove the literal invisible characters (U+FEFF, U+200B, U+200C, U+200D, U+2060) from the updater Re-check regex and from the 'escaped text' example. Write the regex as visible backslash-u escape text covering U+FEFF, U+200B through U+200D, and U+2060. Add a note telling the implementer to double the backslashes inside edit_file/save_file arguments so JSON decoding does not turn them into real characters.
- pr_info/steps/step_1.md:50: in the ALGORITHM block, replace the literal invisible characters in the search_files pattern with the same visible backslash-u escape spelling, or name the characters in words (U+FEFF, U+200B to U+200D, U+2060).
- pr_info/steps/step_1.md:~211 (Checks section): add a check that runs search_files over the four edited files with a regex for U+FEFF, U+200B to U+200D and U+2060, written as escaped text. The check passes only with zero matches.
- pr_info/steps/step_1.md:~74: add an updater bullet next to Draft / Re-check, per the issue comment of 2026-12-08. The bullet says: never type escape sequences for invisible characters into tool arguments, and refer to them by name in words (e.g. 'U+FEFF') instead.
- pr_info/steps/step_1.md:~157/171: add a fallback for unmeasured runtime questions. If the analyst reports a question as not measurable, the supervisor escalates it to the user as an analytical question and does not send it to another analyst round.
- pr_info/steps/step_1.md:~138: limit the existing Workflow step 1 sentence 'Tell the engineer to verify every factual claim in the issue' to round 1 (e.g. 'In round 1, tell the engineer...'), so the paragraph no longer conflicts with the appended 'only the changed sections' rule for later rounds.

**Changes**:

applied
applied
applied
applied
applied
applied
applied

## Round 2 — 2026-12-08

**Findings**:

pr_info/steps/step_1.md:90 — high — The updater regex has two escaping layers and the plan never says which spelling reaches `search_files`. After a verbatim insert, the agent file holds `[\\ufeff\\u200b-\\u200d\\u2060]`. If that text reaches the tool without JSON decoding, the character class holds a reversed range (`b-\`). That makes the regex invalid, so `search_files` falls back to a literal-text search, which never matches. Every re-check would then pass without checking anything (reasoned from regex rules, not run). Line 91's "visible escaped text `\\ufeff`" also shows two backslashes, but the text in a real issue body has one. Fix: name the one exact pattern string the tool must receive. Then have the updater confirm the pattern finds a planted U+FEFF before relying on zero matches.
pr_info/steps/step_1.md:235 — high — Check 4 passes only on zero matches and has no positive control. With the same ambiguity ("backslashes doubled inside the tool argument" on top of a spelling the plan already shows doubled), an invalid regex falls back to a literal search and passes every time. Fix: before trusting zero matches in the four files, run the pattern once against a `.scratch/` probe file that contains a real U+FEFF and require a match there. Delete the probe file afterwards.
pr_info/steps/step_1.md:84 — medium — The new **Invisible characters** bullet ("never type escape sequences for invisible characters into tool arguments") contradicts the **Re-check** bullet at line 89, which requires typing `\ufeff`-style escapes into the `search_files` pattern. An updater that follows the first rule cannot run the second. Fix: scope the rule to body text written with `edit_file`/`save_file`, and name the regex argument as the one allowed exception, spelled exactly.
pr_info/steps/step_1.md:160 — high — Unmeasured runtime questions have no way to reach the analyst. Step 3 (line 179) sends such a question "to the next analyst round to measure". But the new Workflow step 1 text passes only the changed-section headings, and `issue-analyst.md` (line 120) limits that round to those sections. A question outside the changed sections is never measured or reported as "not measurable". Step 6 (line 193) then keeps looping until the round-5 safety valve, which burns the very rounds the issue wants to save. Fix: step 1 also passes the open runtime questions from step 3, worded as questions to measure (a question is not a conclusion), and the analyst bullet allows that measurement outside the named sections.

**Decisions**:

tasks

- pr_info/steps/step_1.md:~90-91: define one exact pattern string that search_files must receive, with exactly one backslash before each escape. In words, it is: open bracket, backslash-u-feff, backslash-u-200b, hyphen, backslash-u-200d, backslash-u-2060, close bracket. State that this single-backslash form is what the tool gets after JSON decoding. Fix the line 91 example so that it also shows one backslash. Add a step: before the updater trusts zero matches, it confirms the pattern matches a planted U+FEFF.
- pr_info/steps/step_1.md:~235 (Check 4): add a positive control. Write a .scratch/ probe file that contains a real U+FEFF character. Run the same search_files pattern against it and require a match, then delete the probe file. Only after that, require zero matches in the four edited files.
- pr_info/steps/step_1.md:~84: limit the **Invisible characters** bullet to body text written with edit_file/save_file. Name the search_files regex argument from the Re-check bullet as the only allowed exception, and refer to it by the exact pattern spelling defined there.
- pr_info/steps/step_1.md:~160/179 and the issue-analyst.md edit (~line 120): have supervisor Workflow step 1 also pass the open runtime questions from step 3 to the analyst. Word them as questions to measure, not as conclusions. Change the analyst bullet so it may measure those questions outside the named changed sections and must report each one as either measured or not measurable.

**Changes**:

applied
applied
applied
applied
applied

## Round 3 — 2026-12-08

**Findings**:

pr_info/steps/step_1.md:100 — high — The updater's **Positive control** bullet can loop forever and blames the wrong thing when it fails. To write a "real U+FEFF" into a `.scratch/` file, the updater must type an escape into a `save_file` argument. In this session, tool arguments arrived verbatim: a search for `\\ufeff` matched a single literal backslash in `pr_info/steps/step_1.md`. So the control file can end up holding the six visible characters `\ufeff` instead of U+FEFF. The search then finds nothing, the bullet says "the pattern did not arrive as written; fix the argument and repeat", and nothing limits how often it repeats. The control is also mostly redundant. Python's regex engine reads a single-backslash `\uXXXX` in the pattern whether the argument arrives verbatim or JSON-decoded into real characters (reasoned from how the regex engine handles escapes, not tested here). The only case it catches is doubled backslashes, and the plan already rules those out. Fix: drop the positive control (KISS; the issue only asks for the regex search). Or keep it with an exit: if the control file contains the visible text `ufeff`, the control file is at fault, not the pattern; after one retry, report failure the way the "Failed re-check" bullet does.
pr_info/steps/step_1.md:252 — high — Check 4a has the same problem and blocks the commit. If `save_file` stores `.scratch/probe_1558_invisible.md` as the visible text `\ufeff` rather than a real U+FEFF, the control never matches. The implementer is told to "fix the argument and repeat", with no limit and no stop-and-report, so Step 1 cannot finish. Fix: confirm that the probe file actually contains the real character before blaming the pattern, and allow at most one retry. If it still fails, write `pr_info/.blocked.txt` the same way the Preconditions do. Or drop 4a and keep 4b's zero-match search, which uses the plan's single-backslash pattern.

**Decisions**:

tasks

- pr_info/steps/step_1.md:~100: delete the updater's **Positive control** bullet, including its 'fix the argument and repeat' loop. Keep only the Re-check regex search using the single-backslash pattern already defined. Remove any other text in the updater bullets that points to the positive control.
- pr_info/steps/step_1.md:~252: delete Check 4a, including the .scratch/probe_1558_invisible.md probe file and its 'fix the argument and repeat' instruction. Keep 4b's zero-match search over the four edited files using the single-backslash pattern, and renumber or reword Check 4 to match.

**Changes**:

applied
applied
applied

## Round 4 — 2026-12-08

**Findings**:

NO FINDINGS

**Decisions**:

dismiss

**Changes**:

dismiss
