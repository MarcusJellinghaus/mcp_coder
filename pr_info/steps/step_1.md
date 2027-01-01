# Step 1: Record the decision and align the docs

## LLM prompt

> Read `pr_info/steps/summary.md` and `pr_info/steps/step_1.md`, then implement step 1.
> Edit only the docs listed there; change no code. Keep each edit as small as possible.

## WHERE

The eight files listed in `summary.md`. Find each passage by its content, not by line
number: sibling issues edit some of these files. If a passage to fix is already gone,
there is nothing to do for it.

## WHAT

No functions or signatures.

### 1. Decision record: `docs/hub/open-decisions.md`

Add a D-32 row after D-31, in the same four-column table:

- **Topic:** Scheduled coordinator job.
- **Decision:** The Jenkins job stays as it is (user, 2027-01-01): one-shot, every
  minute, a supported way to run bot work with or without the hub. No service mode
  ("keep on running") and no headless hub (D-27; D-31's read-only `watch` engine is
  unaffected). `mcp-coder coordinator` stays.
- **Why:** The job is in use and lighter than the hub window. A forever-running driver
  would hold a Jenkins executor and a slot of the `mcp-coder-dev` venv lock forever
  (the venv rebuild needs every slot, so it could never run); its console log would
  grow without bound and something would have to restart it after an abort or an agent
  restart; it would save only about one GitHub call per repo and run, which a disk
  cache could save too.

Align the other rows:

| Row | Change |
|---|---|
| D-01 | Replace "The coordinator CLI may be removed in Phase 2." with "The scheduled job and the coordinator CLI stay (D-32)." Why column: the hub can do the job's work without forcing the switch; rejected options no longer argue that the hub must replace the job. |
| D-15 | Drop "possibly the scheduled … job (…)" from the removals; add "The scheduled job stays (D-32)." |
| D-27 | Replace the "P2: remove … or keep it …" sentence with "The scheduled job stays (D-32)." In Why, replace the executor / log / restart reasons with "Reasons: D-32."; keep the service / Task Scheduler sentence and the rejected options. |
| D-29 | Replace "both log the lock path, G6 checks it" with: only the coordinator cycle logs the lock path and no code compares the paths, so check it by hand. |
| D-93 | "May remove the vscodeclaude CLI commands; the coordinator command stays (D-32)." |

D-31 needs no edit.

### 2. "Job may be removed" statements

| File | Change |
|---|---|
| `docs/hub/requirements.md` §1 | The hub replaces `vscodeclaude launch` / `status` (and the `.bat` loop). It can also do the scheduled job's work; the job stays (D-32). |
| `docs/hub/requirements.md` §5, Phase 2 | Drop the job from the clean-up list; add "The scheduled job stays (D-32)." |
| `docs/hub/architecture.md` §9 | Replace the "Possibly the scheduled … job" bullet with a sentence below the list: the scheduled job stays (D-32). |
| `docs/hub/README.md`, intro | Same change as requirements §1, as one short sentence. |

### 3. Dispatch lock statements

| File | Change |
|---|---|
| `docs/hub/architecture.md` §4, "Same Windows user assumed" | Replace "Both log the lock path; G6 checks they match." with: only the coordinator cycle logs the lock path (the hub mutes that line) and no code compares the paths; check by hand. |
| `docs/hub/architecture.md` §10, "Jenkins agent runs as another Windows user" | Replace the last sentence with: no code compares the lock paths; check by hand before using "both" mode. |
| `docs/coordinator-vscodeclaude.md` § Dispatch lock | Holders: every `mcp-coder coordinator` cycle, and in the hub only the Launch bot cycle and "Hand to bot". The "logs its path" and "prints only one line and exits 0" sentences are about a `coordinator` cycle. |
| `docs/repository-setup/jenkins.md` § Dispatch lock | Same holders instead of "The hub's cycles hold the same lock". The "prints one line and exits 0" and "logs its path" sentences are about a `coordinator` cycle. |

### 4. Additions to `docs/repository-setup/jenkins.md` § Dispatch lock

Add briefly:

- The scheduled job is a supported way to run bot work, with or without the hub.
- The hub's per-repo Launch bot toggles don't limit the job.
- A coordinator in a container has its own `~/.mcp_coder`, so it doesn't share the
  lock with a hub: run only one of the two drivers there.

### 5. Command name and log level

| File | Change |
|---|---|
| `docs/hub/data-inventory/hub-memory-and-settings.md`, row `repos.<name>.bot` | `coordinator run --repo` → `coordinator --repo` |
| `docs/repository-setup/github.md` § Issue body trust, Behaviour table | `coordinator run` → `coordinator`; "One INFO summary per repo" → "One WARNING summary per repo" |

## HOW

Markdown edits only. Table rows stay on one line.

## ALGORITHM

None.

## DATA

None.

## TESTS

- No new or changed tests: docs only.
- Slow or integration tests: none. The existing `tests/docs/` files must still pass.

## Done when

A search of `docs/` finds none of these:

- the scheduled job described as removed, possibly removed or replaced by the hub;
- the hub logging or checking the lock path, or every hub cycle taking the lock;
- a `coordinator run` command (prose and the quoted log line "coordinator run skipped"
  stay).
