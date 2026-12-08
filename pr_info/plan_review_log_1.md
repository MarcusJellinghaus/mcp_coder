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
