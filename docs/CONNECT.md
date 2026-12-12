# Токены и подключение агентов

Обычно всё делает `company-mcp setup`. Здесь описано, что он делает, и как повторить это вручную.

## Файл настроек

`~/.company-mcp/config.yaml` (Windows: `C:\Users\<имя>\.company-mcp\config.yaml`):

```yaml
gateway_url: http://127.0.0.1:8000
servers:
  deepwiki:
    enabled: true
  omd:
    enabled: true
    token: "личный токен"
  airflow:
    enabled: false      # отказ: инструменты не показываются, клиент не напоминает
```

- Сервера нет в файле и токен не нужен: подключается сам.
- Сервера нет в файле и нужен токен: агент получит инструмент `company_mcp_status` с напоминанием.
- Токен вводите только в `setup`, не в чате с агентом.
- При смене адреса шлюза `setup` забывает токены, чтобы не отправить их на чужой адрес.

## Подключение агентов

`<python>` - полный путь к Python из окружения клиента,
например `C:\Users\<имя>\.company-mcp\venv\Scripts\python.exe`.

### Claude Code

```powershell
claude mcp add --scope user company -- <python> -m company_mcp bridge
```

### Codex (`~/.codex/config.toml`)

```toml
[mcp_servers.company]
command = '<python>'
args = ["-m", "company_mcp", "bridge"]
startup_timeout_sec = 60
```

### Cursor (`~/.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "company": {
      "command": "C:\\Users\\<имя>\\.company-mcp\\venv\\Scripts\\python.exe",
      "args": ["-m", "company_mcp", "bridge"]
    }
  }
}
```

Перед изменением файлов `setup` сохраняет копию `<файл>.bak-<дата>`. В копиях может быть всё,
что было в оригинале, включая чужие ключи.

## Если не работает

1. `company-mcp check`.
2. Запущен ли шлюз: откройте http://127.0.0.1:8000/manifest.
3. `check` проверяет получение списка инструментов. Если сервер отдаёт список без проверки токена,
   неверный токен проявится только при вызове.
4. За корпоративным прокси задайте `NO_PROXY=127.0.0.1,localhost` для клиента,
   а `HTTPS_PROXY` для шлюза, если он ходит во внешние серверы через прокси.
5. `setup` не смог изменить `mcp.json` (например, в нём комментарии): добавьте запись вручную.
