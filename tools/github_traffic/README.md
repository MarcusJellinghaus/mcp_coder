# GitHub traffic analysis

Who spends the GitHub API budget (5,000 `core` requests per hour, shared by all
tokens, processes and machines of the account). Read-only. Run from the
repository root with the project venv.

| Script | Question it answers |
|---|---|
| `unlogged_spend.py` | When was the budget spent, and how much of it does the traffic log miss? |
| `hub_log_report.py` | When did the hub start, how fast did each budget run out, which GitHub calls keep failing? |
| `live_spenders.py` | Who is spending right now: a process on this machine, or something elsewhere? |

```bash
python tools/github_traffic/unlogged_spend.py --days 2
python tools/github_traffic/unlogged_spend.py --hours 2 --resource search
python tools/github_traffic/hub_log_report.py --days 2
python tools/github_traffic/live_spenders.py --seconds 60
```

Rankings of the logged requests (command, endpoint, caller) come from
`tools/traffic_log_report.py` in the mcp-workspace repository; see its
`docs/github-traffic.md`.

Unlogged spend, from the last section of `unlogged_spend.py` and the output of
`live_spenders.py`:

- unlogged peak at seconds where the logged column has none → a scheduled job,
  e.g. on Jenkins; both peak together → no conclusion
- `gh` runs listed → the process named under `by` starts them
- no local I/O at that moment → another machine

## Sources

| Source | Where | Gives |
|---|---|---|
| Traffic log | `~/.mcp_coder/logs/github_traffic/` | one line per request, with the account-wide `used` counter |
| Hub log | `~/.mcp_coder/logs/hub.log` | hub starts, exhausted budgets, failed calls |

## Limits

- The traffic log needs `[github] traffic_log = true` in the `config.toml` of
  **each account and machine**, Jenkins agents included. A process reads the
  setting once: restart the hub and MCP servers after switching it on.
- `gh`, IDE extensions and GitHub Desktop never write to the traffic log.
- `live_spenders.py` samples connections twice a second and can miss shorter
  ones.
