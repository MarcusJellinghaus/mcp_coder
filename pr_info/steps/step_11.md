# Step 11: Docs and docstrings, everything else

## LLM prompt
> Read `pr_info/steps/summary.md` and `pr_info/steps/step_11.md`, then implement step 11.
> Replace the CLI with the hub. No migration note. Finish by searching the repo (excluding
> `docs/hub/` and `pr_info/`) for `vscodeclaude launch`, `vscodeclaude status`,
> `mcp-coder vscodeclaude`, `--cleanup`, `--explain`; fix every hit.

## WHERE / WHAT
| File | Change |
|---|---|
| `README.md` | getting-started step 2 and other vscodeclaude lines; say Launch interactive is off by default |
| `docs/architecture/architecture.md` | Interactive sessions |
| `docs/processes-prompts/development-process.md` | Interactive LLM sessions |
| `docs/repository-setup/github.md` | untrusted-body table, lookup count |
| `docs/repository-setup/README.md` | wording where `vscodeclaude` reads as a command |
| `docs/configuration/project-config.md` | `setup` row |
| `docs/configuration/config.md` | CLI mentions; type-stub example `types-tabulate` → `types-PyYAML` |
| `docs/hub/architecture.md` §4 | `status` reference, `launch --cleanup` reference, `fetch_missing=False`, the `.bat` loop rule |
| `docs/hub/data-model.md` | the G-14 rule, both places |
| `src/mcp_coder/hub/core/cycles/interactive_ops.py` | "or the CLI" in the docstring |
| `tests/hub/test_real_data_probe.py` | module docstring |
| `src/mcp_coder/workflows/vscodeclaude/*.py` | any remaining CLI wording (`audit`, `types`, `status`, `cycle`, `issues`, `cleanup`, `assessment`) |

Other `docs/hub/` files are exempt.

## HOW / ALGORITHM / DATA
None.

## TESTS
No new tests; existing `tests/docs/` must pass. Slow / integration: none.
