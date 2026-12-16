# mcp-gateway

One gateway for MCP servers and skills. `company-mcp` configures Claude Code, Codex and Cursor, then exits: agents talk to the gateway directly.

```
Agent ── HTTP + tokens ──> gateway ──> MCP servers
                             └────── git repositories with skills
```

Requires: Python 3.11+, git.

## Run (PowerShell, from the project folder)

Window 1, gateway:
```powershell
python -m venv .venv
.venv\Scripts\pip install .\gateway
.venv\Scripts\python gateway\gateway.py
```

Window 2, client:
```powershell
python -m venv $HOME\.company-mcp\venv
& $HOME\.company-mcp\venv\Scripts\pip install .\client
& $HOME\.company-mcp\venv\Scripts\company-mcp setup
```

The same with scripts: `start-gateway.ps1`, `install.ps1`.

## Tasks

| Task | Where |
|---|---|
| add an MCP server | `gateway/servers.yaml`, restart the gateway |
| add a skills repository | [docs/SKILLS.md](docs/SKILLS.md) |
| install or update the client | [docs/INSTALL.md](docs/INSTALL.md) |
| tokens and manual setup | [docs/CONNECT.md](docs/CONNECT.md) |

## Tests

```powershell
.venv\Scripts\pip install .\gateway .\client pytest
.venv\Scripts\python -m pytest tests
```

## Limitations

- The gateway has no login: do not expose it beyond `127.0.0.1`.
- Tokens are stored in plain text in `~/.company-mcp/config.yaml` and in each agent's config.
- Only MCP servers with Streamable HTTP can be proxied.
- Client messages (prompts and output) are in Russian.
