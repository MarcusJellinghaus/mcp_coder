# Step 2: Add `## Contributing` to `README.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_2.md`) exactly. Edit only `README.md`. Step 1 must be
> done: if `docs/CONTRIBUTING.md` has no `## How to contribute` heading, write
> one line to `pr_info/.blocked.txt` and stop. Produce one commit.

## WHERE

- `README.md` (modify)

## WHAT

No functions. Add a new `## Contributing` section between `## Related projects`
and `## Security and license`. Leave the existing Documentation bullet
("[Contributing](docs/CONTRIBUTING.md): developing MCP Coder itself") unchanged.

## HOW

- Relative link `docs/CONTRIBUTING.md` (exists), with no anchor, like the
  existing README links.
- No stages in this section; the details live in `docs/CONTRIBUTING.md`.
- The bug-report invitation carries a short pointer to `SECURITY.md` (relative
  link `SECURITY.md`, exists), so it doesn't cover security problems. Security
  details stay in `SECURITY.md`.

## ALGORITHM

```
locate "## Security and license"
insert "## Contributing" + two sentences + blank line before it
```

## DATA

Draft content:

```markdown
## Contributing

Thank you for your interest! Bug reports, ideas and feedback are very welcome
as issues (security problems: see [SECURITY.md](SECURITY.md)). Issues here
are implemented through MCP Coder's own pipeline, so please open an issue
instead of a pull request; see
[Contributing](docs/CONTRIBUTING.md).
```

## Acceptance (issue criteria covered)

- The README has a `## Contributing` section with a short summary of the
  policy and a link to `docs/CONTRIBUTING.md`.
- The existing bullet stays.
- Friendly tone. No code changes.

## TESTS

- Test files to write or change: none (Markdown only; no test reads this file).
- Slow or integration tests: none.
- Manual check: read `docs/CONTRIBUTING.md` and `SECURITY.md` to confirm the
  links resolve.
