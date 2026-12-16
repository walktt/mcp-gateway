# Tokens and connection

`company-mcp setup` does everything itself. Below is the same by hand.

## ~/.company-mcp/config.yaml

```yaml
gateway_url: http://127.0.0.1:8000
servers:
  deepwiki: {enabled: true}
  omd: {enabled: true, token: "<personal token>"}
  airflow: {enabled: false}      # declined: not shown, no reminders
```

- A new server without a token appears on its own.
- A new server with a token: the gateway shows the `company_mcp_status` tool; run `setup`.
- Enter tokens only in `setup` or `enable`, never in the chat.
- The token page is set by `token_url` in `gateway/servers.yaml`.
- When the gateway address changes, tokens are forgotten.

## Headers

| Header | Value |
|---|---|
| `X-<server>-Token` | your token; only for enabled servers |
| `X-Disabled-Servers` | disabled servers, comma-separated |

## Agents

Claude Code, `~/.claude.json` (close Claude Code before changing it):
```json
{"mcpServers": {"company": {"type": "http", "url": "http://127.0.0.1:8000/mcp",
  "headers": {"X-omd-Token": "<token>"}}}}
```

Codex, `~/.codex/config.toml`:
```toml
[mcp_servers.company]
url = "http://127.0.0.1:8000/mcp"
http_headers = { "X-omd-Token" = "<token>" }
```

Cursor, `~/.cursor/mcp.json`:
```json
{"mcpServers": {"company": {"url": "http://127.0.0.1:8000/mcp",
  "headers": {"X-omd-Token": "<token>"}}}}
```

Before changing a file, `setup` saves a copy `<file>.bak-<date>`. Both the configs and the copies contain
tokens: do not publish them.

## Troubleshooting

| Problem | What to do |
|---|---|
| any | `company-mcp check` |
| gateway unreachable | open http://127.0.0.1:8000/manifest |
| corporate proxy | agents: `NO_PROXY=127.0.0.1,localhost`; gateway: `HTTPS_PROXY` |
| `mcp.json` with comments | add the entry by hand |
| `check` is ok but a call fails | check the token: the tool list may be served without it |
