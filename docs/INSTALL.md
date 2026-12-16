# company-mcp client

Requires Python 3.11+. Install it in a separate environment.

## Install from the repository folder

```powershell
python -m venv $HOME\.company-mcp\venv
& $HOME\.company-mcp\venv\Scripts\pip install .\client
& $HOME\.company-mcp\venv\Scripts\company-mcp setup
```

Linux and macOS: the executables are in `venv/bin/`.

## Install from Nexus

Instead of `.\client`:

```powershell
& $HOME\.company-mcp\venv\Scripts\pip install company-mcp --index-url https://<nexus>/repository/<pypi-group>/simple
```

Use `--index-url` only: with `--extra-index-url` a foreign package from public PyPI may be installed.

## Update

The same `pip install` command with `--upgrade`, then `company-mcp setup`.

## Publish to Nexus

Increase `version` in `client/pyproject.toml`, then:

```powershell
pip install build twine
python -m build client
twine upload --repository-url https://<nexus>/repository/<pypi-hosted>/ client/dist/*
```

## Commands

`& $HOME\.company-mcp\venv\Scripts\company-mcp <command>`

| Command | Action |
|---|---|
| `setup` | gateway address, tokens, agent configs, skills, check |
| `setup --reset-token <server>` | replace a token |
| `enable <server>`, `disable <server>` | enable or disable a server |
| `sync` | update skills |
| `check` | state of servers and skills |

For each new server with a personal token, `setup` asks `[y/N]`. On `y` it opens the token page
(if the gateway defines one) and waits for the token. `enable` and `--reset-token` open it right away.

The client runs only on these commands and does not stay resident.
`setup`, `enable` and `disable` rewrite the agent configs; restart the agents afterwards.
