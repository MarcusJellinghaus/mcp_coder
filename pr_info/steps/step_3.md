# Step 3 — `/approve` Action with the blocked target; approval fields on 01 / 01b; regenerate once

## LLM prompt

> Read `pr_info/steps/summary.md`, then implement `pr_info/steps/step_3.md` exactly. Write the generator tests first, then rewrite `generate_approve_command_yml()` as a plain-JS template, add the approval fields to `labels.json`, and regenerate the committed workflow and doc snippets with the scratch probe described below (delete the probe afterwards). Run format, pylint, mypy and the fast pytest set; all must pass. Make one commit.

## Goal

The generated `/approve` Action parks a natively blocked 01 / 01b issue at 01b and promotes everything else to `promotes_to`, posting one of these comments: "promoted to", "parked at", "still blocked by", or "the token cannot read".

## WHERE

- `src/mcp_coder/cli/commands/define_labels_actions.py`
- `src/mcp_coder/config/labels.json`: on `status-01:created` and `status-01b:analysed-awaiting-blocker`, set `"promotes_to": "status-02:awaiting-planning"` and `"promotes_to_when_blocked": "status-01b:analysed-awaiting-blocker"`
- Regenerated: `.github/workflows/approve-command.yml`, `docs/getting-started/label-setup.md`, `docs/repository-setup/github.md`
- Tests: `tests/cli/commands/test_define_labels_actions.py`, `tests/config/test_label_config.py` (bundled `get_promotions()` expectation)

## WHAT

```python
import json
import textwrap

_APPROVE_SCRIPT = r"""..."""  # plain JavaScript, one placeholder: __PROMOTIONS__

def generate_approve_command_yml(promotions: list[tuple[str, str, str | None]]) -> str:
    """Return approve-command.yml; promotions are (current, promotes_to, promotes_to_when_blocked)."""
```

## HOW

- Keep the YAML header (name, `on`, `permissions: {}`, the job's `if:` gate, `permissions: issues: write`, `uses: {_GITHUB_SCRIPT_REF}`, `script: |`) exactly as today, as a short f-string.
- Append the script: `textwrap.indent(_APPROVE_SCRIPT.replace("__PROMOTIONS__", promotions_json), " " * 12)`.
- `promotions_json = json.dumps({c: {"to": t, "whenBlocked": b} for c, t, b in promotions})` puts the whole object on one line; `None` becomes `null`.
- `_APPROVE_SCRIPT` is a **raw** string, so `\`` and `\n` reach JavaScript unchanged. It contains no `{{`, no `${{`, and no Python formatting.
- `status_list` and the per-line promotion building are deleted. The "Cannot promote" list is built in JavaScript.

## ALGORITHM (JavaScript in `_APPROVE_SCRIPT`)

```
if comment.trim() !== '/approve' → return
current = first key of promotions found in the issue labels; none → "⚠️ Cannot promote … one of these statuses:\n- `s`…\n\nCurrent labels: …"; return
{to, whenBlocked} = promotions[current]; target = to; blockers = ''
if whenBlocked: try GET issue → open = data.issue_dependencies_summary?.blocked_by ?? 0
    catch → core.warning(...); open = 0   (blocker check failed → promotes_to)
if open > 0: target = whenBlocked; list blocked_by (per_page: 100, .catch → []), keep state === 'open', name #N or owner/repo#N
    blockers = names.length ? `blocked by ${names.join(', ')}` : `blocked by ${open} issue(s) the token cannot read`
target === current → comment "⏸️ Not promoted: `current` is still ${blockers}."; return
removeLabel(current).catch(()=>{}); addLabels([target]); comment parked ("⏸️ Parked at `target`: ${blockers}, re-analysis once it is merged.") if open > 0 else "✅ Status promoted to `target` (from `current`)."
```

Reference script (adapt freely, keeping the behaviour):

```javascript
const comment = context.payload.comment.body.trim();

// Only process if comment is exactly /approve
if (comment !== '/approve') {
  return;
}

const { owner, repo } = context.repo;
const issue = context.payload.issue;
const labels = issue.labels.map(l => l.name);

// current status -> { to: promotes_to, whenBlocked: promotes_to_when_blocked }
const promotions = __PROMOTIONS__;

const say = body => github.rest.issues.createComment({ owner, repo, issue_number: issue.number, body });

const current = Object.keys(promotions).find(status => labels.includes(status));
if (!current) {
  const allowed = Object.keys(promotions).map(status => `- \`${status}\``).join('\n');
  const statuses = labels.filter(l => l.startsWith('status-')).join(', ') || 'none';
  await say(`⚠️ Cannot promote issue. The issue must have one of these statuses:\n${allowed}\n\nCurrent labels: ${statuses}`);
  return;
}

const { to, whenBlocked } = promotions[current];
let openBlockers = 0;
if (whenBlocked) {
  try {
    const { data } = await github.rest.issues.get({ owner, repo, issue_number: issue.number });
    // Open count includes blockers the token cannot read
    openBlockers = data.issue_dependencies_summary?.blocked_by ?? 0;
  } catch (error) {
    core.warning(`Blocker check failed, promoting to ${to}: ${error.message}`);
  }
}

let target = to;
let blockers = '';
if (openBlockers > 0) {
  target = whenBlocked;
  // The endpoint has no state filter; it lists only blockers the token can read
  const { data: refs } = await github.request(
    'GET /repos/{owner}/{repo}/issues/{issue_number}/dependencies/blocked_by',
    { owner, repo, issue_number: issue.number, per_page: 100 }
  ).catch(() => ({ data: [] }));
  const here = `${owner}/${repo}`.toLowerCase();
  const names = refs.filter(ref => ref.state === 'open').map(ref => {
    const fullName = ref.repository_url.split('/repos/')[1];
    return fullName.toLowerCase() === here ? `#${ref.number}` : `${fullName}#${ref.number}`;
  });
  blockers = names.length
    ? `blocked by ${names.join(', ')}`
    : `blocked by ${openBlockers} issue(s) the token cannot read`;
}

if (target === current) {
  await say(`⏸️ Not promoted: \`${current}\` is still ${blockers}.`);
  return;
}

await github.rest.issues.removeLabel({ owner, repo, issue_number: issue.number, name: current })
  .catch(() => {}); // Ignore errors if label doesn't exist
await github.rest.issues.addLabels({ owner, repo, issue_number: issue.number, labels: [target] });

if (openBlockers > 0) {
  await say(`⏸️ Parked at \`${target}\`: ${blockers}, re-analysis once it is merged.`);
} else {
  await say(`✅ Status promoted to \`${target}\` (from \`${current}\`).`);
}
```

## DATA

- `get_promotions(bundled)` now: 01 → (02, 01b), 01b → (02, 01b), 04 → (05, None), 07 → (08, None).
- The promotions line in the generated YAML looks like `const promotions = {"status-01:created": {"to": "status-02:awaiting-planning", "whenBlocked": "status-01b:analysed-awaiting-blocker"}, ...};`

## Tests (write first)

In `tests/cli/commands/test_define_labels_actions.py`, add a helper `_script(content) -> str` returning `yaml.safe_load(content)["jobs"]["handle-approve"]["steps"][0]["with"]["script"]`.

Use `promotions = [("status-01:created", "status-02:awaiting-planning", "status-01b:analysed-awaiting-blocker"), ("status-01b:analysed-awaiting-blocker", "status-02:awaiting-planning", "status-01b:analysed-awaiting-blocker"), ("status-04:plan-review", "status-05:plan-ready", None)]`.

- Promotions object: extract the line starting with `const promotions = ` from the script, strip the prefix and the trailing `;`, and `json.loads` it. It equals `{c: {"to": t, "whenBlocked": b}}` for every tuple, with `None` as `None`.
- The script contains each of:
  - `issue_dependencies_summary`
  - `dependencies/blocked_by`
  - `per_page: 100`
  - `state === 'open'`
  - `re-analysis once it is merged`
  - `is still`
  - `the token cannot read`
  - `Status promoted to`
  - `core.warning(`
  - `Cannot promote issue`
- No `${{` in the script.
- `parsed["permissions"] == {}`, and `parsed["jobs"]["handle-approve"]["permissions"] == {"issues": "write"}`.
- `test_multiple_promotions_valid_yaml`: valid YAML; all current statuses appear in the promotions object (replaces the old status-list string assertion).
- `test_success_comment_separator` → rename to `test_generic_success_comment`: asserts "Status promoted to" and no "The bot can now pick up".
- `test_empty_promotions`: still valid YAML; the promotions object is `{}`.
- `tests/config/test_label_config.py`: update the bundled `get_promotions()` expectation to the four tuples above.

## Regenerate committed files (after the tests pass, except `TestGeneratedWorkflowsConsistency`)

Create `.scratch/test_probe_1568_regen.py` and run it with `mcp__mcp-tools-py__run_pytest_check(extra_args=["-p", "no:cacheprovider", ".scratch/test_probe_1568_regen.py"])`:

```python
from pathlib import Path

from mcp_coder.cli.commands.define_labels_actions import write_github_actions
from mcp_coder.config.label_config import get_labels_config_path, load_labels_config
from mcp_coder.utils.text_io import write_repo_text

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCS = ["docs/getting-started/label-setup.md", "docs/repository-setup/github.md"]


def test_regenerate() -> None:
    workflow = REPO_ROOT / ".github" / "workflows" / "approve-command.yml"
    old = workflow.read_text(encoding="utf-8")
    write_github_actions(REPO_ROOT, load_labels_config(get_labels_config_path()))
    new = workflow.read_text(encoding="utf-8")
    for doc in DOCS:
        path = REPO_ROOT / doc
        text = path.read_text(encoding="utf-8")
        assert old in text, doc
        write_repo_text(path, text.replace(old, new))
```

- If the probe's `assert old in text` fails (the doc snippet already differs from the committed workflow), write one line to `pr_info/.blocked.txt` and stop.
- Delete the probe (`delete_this_file`) afterwards. Then `TestGeneratedWorkflowsConsistency` must pass, and the regenerated files must have LF line endings.
- This commit changes `.github/workflows/approve-command.yml`. GitHub rejects such a push unless the token has the `workflow` scope (assumed present). If the push is rejected for a missing `workflow` scope, stop and report — no workaround.
