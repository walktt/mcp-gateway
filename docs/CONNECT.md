# Токены и подключение

`company-mcp setup` делает всё сам. Ниже то же вручную.

## ~/.company-mcp/config.yaml

```yaml
gateway_url: http://127.0.0.1:8000
servers:
  deepwiki: {enabled: true}
  omd: {enabled: true, token: "<личный токен>"}
  airflow: {enabled: false}      # отказ: не показывается и не напоминает
```

- Новый сервер без токена подключается сам.
- Новый сервер с токеном: агент получает инструмент `company_mcp_status`, выполните `setup`.
- Токен вводите только в `setup`, не в чате.
- При смене адреса шлюза токены забываются.

## Агенты

`<python>`: `C:\Users\<имя>\.company-mcp\venv\Scripts\python.exe`

Claude Code:
```powershell
claude mcp add --scope user company -- <python> -m company_mcp bridge
```

Codex, `~/.codex/config.toml`:
```toml
[mcp_servers.company]
command = '<python>'
args = ["-m", "company_mcp", "bridge"]
startup_timeout_sec = 60
```

Cursor, `~/.cursor/mcp.json` (в пути двойные `\\`):
```json
{"mcpServers": {"company": {"command": "<python>", "args": ["-m", "company_mcp", "bridge"]}}}
```

`setup` перед изменением сохраняет копию `<файл>.bak-<дата>`; в ней могут быть ваши ключи.

## Если не работает

| Проблема | Что сделать |
|---|---|
| любая | `company-mcp check` |
| шлюз недоступен | открыть http://127.0.0.1:8000/manifest |
| корпоративный прокси | клиенту `NO_PROXY=127.0.0.1,localhost`, шлюзу `HTTPS_PROXY` |
| `mcp.json` с комментариями | добавить запись вручную |
| `check` ok, а вызов падает | проверить токен: список инструментов может отдаваться без него |
