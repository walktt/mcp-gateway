# mcp-gateway

Один MCP-шлюз перед многими MCP-серверами и клиент `company-mcp`, который подключает к нему
Claude Code, Codex и Cursor.

```
Агент ── stdio ──> company-mcp bridge ── HTTP + токены ──> шлюз ──> MCP-серверы
                        │                                   │
              ~/.company-mcp/config.yaml           gateway/servers.yaml
```

## Быстрый старт (Windows, Python 3.10+)

1. В первом окне PowerShell запустите шлюз:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\start-gateway.ps1
   ```
2. Во втором окне установите и настройте клиента:
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\install.ps1
   ```
   На вопрос об адресе нажмите Enter.
3. Перезапустите агентов и попросите, например: «Найди во ВкусВилле кефир».

Шлюз должен работать, пока вы пользуетесь агентами.

## Новый MCP-сервер

Добавьте блок в `gateway/servers.yaml`, закоммитьте, перезапустите шлюз и агентов.
Если у сервера личный токен, выполните `company-mcp setup` (как вызвать команду: docs/INSTALL.md).

## Документация

- [docs/INSTALL.md](docs/INSTALL.md) - установка клиента: вручную и из Nexus
- [docs/CONNECT.md](docs/CONNECT.md) - токены и подключение агентов
- [docs/SKILLS_PLAN.md](docs/SKILLS_PLAN.md) - план Skills over MCP (ещё не реализовано)

## Тесты

```powershell
.venv\Scripts\pip install .\gateway .\client pytest
.venv\Scripts\python -m pytest tests
```

Тесты поднимают локальные тестовые серверы, интернет им не нужен.

## Ограничения

- У шлюза нет собственного входа. Он слушает только `127.0.0.1`; не открывайте его в сеть без авторизации.
- Токены пользователя лежат в `~/.company-mcp/config.yaml` открытым текстом.
- Шлюз проксирует только серверы с Streamable HTTP, не stdio.
