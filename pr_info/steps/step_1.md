# Step 1: Restructure `docs/CONTRIBUTING.md`

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement this step
> (`pr_info/steps/step_1.md`) exactly. Edit only `docs/CONTRIBUTING.md`. Keep
> the tone friendly and appreciative. Verify each new link by reading its
> target. Produce one commit.

## WHERE

- `docs/CONTRIBUTING.md` (modify)

## WHAT

No functions. Target structure of the file:

```
# Contributing to MCP Coder
## How to contribute        <- new
## Developing MCP Coder     <- existing intro + "Specific to this repo" list, unchanged
```

## HOW

Links are relative to `docs/`:

- `processes-prompts/development-process.md` (exists)
- `../SECURITY.md` (exists)

No anchors. The existing last line, "Report vulnerabilities as described in
[SECURITY.md](../SECURITY.md).", is removed: its content moves into the
bug-reports bullet so it appears only once.

## ALGORITHM

```
insert "## How to contribute" directly after the title
  thanks + welcome list (security note on the bug-reports bullet)
  PR policy bullet with reason, pipeline link + stages in one line, scope
  outside-input sentence with SECURITY.md link
insert "## Developing MCP Coder" before the existing intro; leave intro + list unchanged
delete the trailing vulnerability line
```

## DATA

Draft content for the new section. Adjust the wording if needed, but keep
every point:

```markdown
## How to contribute

Thank you for your interest in MCP Coder! These contributions help most:

- **Bug reports**, ideally with reproduction steps. Security problems are the
  exception: report them privately as described in [SECURITY.md](../SECURITY.md),
  not as a public issue.
- **Ideas and feedback**, as new issues or comments on existing ones.
- **Reports from using MCP Coder on your own projects**: what worked, what
  didn't.

MCP Coder is developed with MCP Coder, and that is how the tool is tested and
improved:

- **Issues are implemented through mcp-coder's own pipeline, with the
  maintainer reviewing at the gates. Please don't start on an implementation.**
  The pipeline runs refine → plan → plan review → implement → code review →
  PR → merge ([Development Process](processes-prompts/development-process.md)).
- So please open an issue instead of a pull request, also for typos and small
  docs fixes. This applies to this repository.

The maintainer reads new issues and comments first; the automated workflows
don't act on them until then (see [SECURITY.md](../SECURITY.md)).

## Developing MCP Coder

MCP Coder is developed with MCP Coder: ...   (existing text, unchanged)
```

## Acceptance (issue criteria covered)

- Opens with "How to contribute" and lists the welcome contributions.
- Explains the pipeline and the PR policy with no exceptions, its reason and
  its scope (this repository).
- Security note sits next to "bug reports".
- Existing intro and link list are unchanged under the second heading.
- No promise that outside issues or comments are picked up automatically.

## TESTS

- Test files to write or change: none (Markdown only; no test reads this file).
- Slow or integration tests: none.
- Manual check: read `docs/processes-prompts/development-process.md` and
  `SECURITY.md` to confirm the links resolve.
