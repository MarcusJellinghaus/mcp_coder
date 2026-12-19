# review-plan review log 1

## Round 1 — 2026-12-19

**Findings**:

pr_info/steps/step_4.md:97 — medium — `questions_left_out = len(points) - MAX_OPEN_QUESTIONS` doesn't count the open questions already in the draft. The drafter must keep at most 5 questions in total, so when existing questions take up slots, more points get dropped than the summary reports. Base the count on the free slots, e.g. `max(0, open_question_count(draft) + len(points) - MAX_OPEN_QUESTIONS)`, and add a test where the draft already has questions.
pr_info/steps/step_4.md:41 — medium — The supervisor prompt says to check the draft "against the issue text, the answers and the layout rules above", but the supervisor is a separate session. The algorithm (line 92) passes it only the draft. State that its first turn also gets the issue text, answers and linked issues in data fences, plus the layout rules, and test it.
pr_info/steps/step_7.md:30 — medium — The project runs `mypy strict = true`, so `no_implicit_reexport` is on. `from .steps import IssueData` then fails unless `steps.py` exports `IssueData` explicitly (`__all__` or `import IssueData as IssueData`). The plan says `steps.py` "imports it anyway", which isn't enough. Add the explicit re-export to step 5 or step 7.
pr_info/steps/step_1.md:71 — medium — `limit_problems` doesn't reject a `---` line or `NOTES_HEADING` in the draft, although the prompt forbids both and `compose_body` adds them itself. Old-layout issues (like #1933) contain both, so the LLM is likely to copy them. The result would be a duplicated rule and heading, and the upper/lower split in `compose_body` would go wrong. Add both to the forbidden checks and the tests.
pr_info/steps/step_1.md:94 — medium — No round-trip test for `original_idea(compose_body(draft, original, base)) == original` (with CRLF text and leading/trailing newlines). Without it, the "Original idea is never changed" rule can drift across later runs, for example a newline added per run. Add it as a test.
pr_info/steps/step_1.md:52 — low — `run_kind` "count each marker line" doesn't say whether a line must equal the marker or just contain it. With a contains-match, an issue that mentions the markers inline (#1933's own body does) becomes `INVALID`. Require whole-line equality after `strip` and add a test with an inline mention.

**Decisions**:

tasks

- pr_info/steps/step_4.md:97 — Base `questions_left_out` on the free question slots. Replace `len(points) - MAX_OPEN_QUESTIONS` with `max(0, open_question_count(draft) + len(points) - MAX_OPEN_QUESTIONS)`. Add a planned test where the draft already contains open questions and the reported count must match the number of points actually dropped.
- pr_info/steps/step_4.md:41 and :92 — The supervisor runs in a separate session, so the algorithm must pass it more than the draft. State that the supervisor's first turn also gets the issue text, the answers and the linked issues inside data fences, plus the layout rules. Make the prompt text match that, and add a planned test asserting these inputs appear in the supervisor's first prompt.
- pr_info/steps/step_7.md:30 (and step 5 if `steps.py` is defined there) — mypy strict sets `no_implicit_reexport`, so `from .steps import IssueData` needs an explicit re-export. Specify that `steps.py` re-exports `IssueData`, either through `__all__` or `from ... import IssueData as IssueData`. Replace the wording that it 'imports it anyway'.
- pr_info/steps/step_1.md:71 — Extend `limit_problems` to reject a draft that contains a `---` separator line or the `NOTES_HEADING`, because `compose_body` adds both itself. Add planned tests for each case, including a draft copied from an old-layout body like #1933.
- pr_info/steps/step_1.md:94 — Add a planned round-trip test: `original_idea(compose_body(draft, original, base)) == original`. Cover CRLF line endings and leading/trailing newlines in `original`, so repeated runs never change the Original idea section.
- pr_info/steps/step_1.md:52 — In `run_kind`, count a line as a marker only when the whole line, after `strip()`, equals the marker. A line that merely contains it must not count. Add a planned test where a body mentions the markers inline and must not be classified `INVALID`.

**Changes**:

applied
applied
applied
applied
applied
applied
applied
