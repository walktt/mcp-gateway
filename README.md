# mcp-gateway

Один шлюз для MCP-серверов и skills. `company-mcp` настраивает Claude Code, Codex и Cursor и завершается: агенты ходят в шлюз напрямую.

```
Агент ── HTTP + токены ──> шлюз ──> MCP-серверы
                             └────── git-репозитории skills
```

Нужно: Python 3.11+, git.

## Запуск (PowerShell, из папки проекта)

Окно 1, шлюз:
```powershell
python -m venv .venv
.venv\Scripts\pip install .\gateway
.venv\Scripts\python gateway\gateway.py
```

Окно 2, клиент:
```powershell
python -m venv $HOME\.company-mcp\venv
& $HOME\.company-mcp\venv\Scripts\pip install .\client
& $HOME\.company-mcp\venv\Scripts\company-mcp setup
```

То же скриптами: `start-gateway.ps1`, `install.ps1`.

## Задачи

| Задача | Где |
|---|---|
| добавить MCP-сервер | `gateway/servers.yaml`, перезапустить шлюз |
| добавить репозиторий skills | [docs/SKILLS.md](docs/SKILLS.md) |
| установить или обновить клиента | [docs/INSTALL.md](docs/INSTALL.md) |
| токены и ручное подключение | [docs/CONNECT.md](docs/CONNECT.md) |

## Тесты

```powershell
.venv\Scripts\pip install .\gateway .\client pytest
.venv\Scripts\python -m pytest tests
```

## Ограничения

- У шлюза нет входа: не открывайте его дальше `127.0.0.1`.
- Токены лежат открытым текстом в `~/.company-mcp/config.yaml` и в настройках каждого агента.
- Проксируются только MCP-серверы со Streamable HTTP.
